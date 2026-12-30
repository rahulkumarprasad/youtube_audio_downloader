const form = document.getElementById("form");
const bar = document.getElementById("bar");
const statusMessage = document.getElementById("statusMessage");
const submitBtn = document.getElementById("submitBtn");
const cancelDownloadBtn = document.getElementById("cancelDownloadBtn");
const urlInput = document.getElementById("url");
const playlistCheckbox = document.getElementById("playlists");
const urlHint = document.getElementById("urlHint");
let activeJobId = null;
let pollTimer = null;

function setStatus(message, isError = false) {
    statusMessage.textContent = message;
    statusMessage.style.color = isError ? "#b22222" : "#0b5fff";
}

function resetForm() {
    submitBtn.disabled = false;
    submitBtn.textContent = "Download";
    activeJobId = null;
    if (cancelDownloadBtn) {
        cancelDownloadBtn.classList.add("hidden");
        cancelDownloadBtn.disabled = false;
    }
}

function showCancelButton() {
    if (cancelDownloadBtn) {
        cancelDownloadBtn.classList.remove("hidden");
    }
}

function finishDownload(job) {
    const skipped = job.skipped || [];
    let message = "Download complete. Check the Downloads page.";
    if (skipped.length > 0) {
        const firstReasons = skipped.slice(0, 3).map(item => item.reason || "unknown reason");
        message = `Download complete. ${skipped.length} video(s) were skipped: ${firstReasons.join("; ")}`;
    }
    setStatus(message);
    resetForm();
    window.location.href = "/downloads";
}

function pollJob(jobId) {
    activeJobId = jobId;
    showCancelButton();
    clearInterval(pollTimer);
    pollTimer = setInterval(async () => {
        try {
            const response = await fetch(`/jobs/${jobId}`);
            const job = await response.json();
            if (!response.ok) {
                clearInterval(pollTimer);
                setStatus(job.message || "Could not read download progress.", true);
                resetForm();
                return;
            }
            bar.value = job.progress || 0;
            if (job.message) {
                setStatus(job.message, job.status === "failed" || job.status === "cancelled");
            }
            if (job.status === "completed") {
                clearInterval(pollTimer);
                finishDownload(job);
            } else if (job.status === "failed") {
                clearInterval(pollTimer);
                setStatus(job.error || job.message || "Download failed.", true);
                resetForm();
            } else if (job.status === "cancelled") {
                clearInterval(pollTimer);
                setStatus("Download cancelled.", true);
                resetForm();
            }
        } catch (error) {
            clearInterval(pollTimer);
            setStatus("Network error while checking download progress.", true);
            resetForm();
        }
    }, 500);
}

if (cancelDownloadBtn) {
    cancelDownloadBtn.addEventListener("click", async () => {
        if (!activeJobId) {
            return;
        }
        cancelDownloadBtn.disabled = true;
        setStatus("Cancelling download...");
        try {
            await fetch(`/jobs/${encodeURIComponent(activeJobId)}/cancel`, { method: "POST" });
        } catch (error) {
            setStatus("Could not cancel the download.", true);
            cancelDownloadBtn.disabled = false;
        }
    });
}

async function startDownload(formData) {
    const response = await fetch("/start", { method: "POST", body: formData });
    const result = await response.json();
    return { response, result };
}

async function inspectUrl() {
    const value = urlInput.value.trim();
    if (!value) {
        urlHint.textContent = "";
        return;
    }
    try {
        const response = await fetch(`/inspect?url=${encodeURIComponent(value)}`);
        const result = await response.json();
        if (!response.ok) {
            urlHint.textContent = result.message || "This does not look like a supported YouTube link.";
            return;
        }
        if (result.playlist_only || result.channel) {
            playlistCheckbox.checked = true;
            urlHint.textContent = result.channel
                ? "Channel link detected. Playlist mode is required and has been enabled."
                : "Playlist link detected. The full playlist will be downloaded.";
        } else if (result.mix) {
            if (result.playlist_id === "RDMM") {
                urlHint.textContent = playlistCheckbox.checked
                    ? "My Mix detected. If YouTube hides the personal mix, the public radio mix for this video will be downloaded."
                    : "My Mix detected. Only this video will be downloaded unless playlist mode is enabled.";
            } else {
                urlHint.textContent = playlistCheckbox.checked
                    ? "Mix detected. The Mix will be downloaded."
                    : "Mix detected. Only this video will be downloaded unless playlist mode is enabled.";
            }
        } else if (result.playlist_id) {
            urlHint.textContent = playlistCheckbox.checked
                ? "This video is part of a playlist. The playlist will be downloaded."
                : "This video is part of a playlist. Only this video will be downloaded unless playlist mode is enabled.";
        } else {
            urlHint.textContent = `Detected ${result.kind.replaceAll("_", " ")} link.`;
        }
    } catch (error) {
        urlHint.textContent = "";
    }
}

let inspectTimer = null;
function scheduleInspect() {
    clearTimeout(inspectTimer);
    inspectTimer = setTimeout(inspectUrl, 250);
}

urlInput.addEventListener("blur", inspectUrl);
urlInput.addEventListener("change", inspectUrl);
urlInput.addEventListener("input", scheduleInspect);
urlInput.addEventListener("paste", scheduleInspect);

form.onsubmit = async (event) => {
    event.preventDefault();
    bar.value = 0;
    submitBtn.disabled = true;
    submitBtn.textContent = "Downloading...";
    setStatus("Starting download...");

    const data = new FormData(form);

    try {
        let { response, result } = await startDownload(data);

        if (response.status === 409 && result.status === "duplicate") {
            const shouldOverride = confirm("This video or playlist already exists in downloads. Download it again?");
            if (!shouldOverride) {
                setStatus(result.message, true);
                resetForm();
                return;
            }
            const overrideData = new FormData(form);
            overrideData.set("override", "true");
            ({ response, result } = await startDownload(overrideData));
        }

        if (!response.ok) {
            setStatus(result.message || "Download could not start.", true);
            resetForm();
            return;
        }

        if (result.auto_playlist) {
            setStatus("Playlist or channel link detected. Downloading the collection...");
        }
        pollJob(result.job_id);
    } catch (error) {
        setStatus("Network error while starting the download.", true);
        resetForm();
    }
};
