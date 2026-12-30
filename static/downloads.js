const downloadSearchForm = document.getElementById("downloadSearchForm");
const filterInput = document.getElementById("downloadFilter");
const downloadSearchBtn = document.getElementById("downloadSearchBtn");
const downloadSearchStatus = document.getElementById("downloadSearchStatus");
const downloadAudio = document.getElementById("downloadAudio");
const downloadPlayerStatus = document.getElementById("downloadPlayerStatus");

function highlightPlayingRow(button) {
    document.querySelectorAll(".track-row.playing").forEach((row) => {
        row.classList.remove("playing");
    });
    const row = button.closest(".track-row");
    if (!row) {
        return;
    }
    row.classList.add("playing");
    row.scrollIntoView({ behavior: "smooth", block: "center", inline: "nearest" });
}

function playLocal(button) {
    const src = button.getAttribute("data-src");
    const title = button.getAttribute("data-title") || "Downloaded song";
    highlightPlayingRow(button);
    downloadAudio.src = src;
    downloadAudio.play().then(() => {
        downloadPlayerStatus.textContent = `Playing: ${title}`;
    }).catch(() => {
        downloadPlayerStatus.textContent = "Could not play this downloaded file.";
    });
}

function applyDownloadSearch(query) {
    const cleaned = String(query || "").trim().toLowerCase();
    let visibleCount = 0;
    document.querySelectorAll("[data-filter-text]").forEach((row) => {
        const text = (row.getAttribute("data-filter-text") || "").toLowerCase();
        const visible = !cleaned || text.includes(cleaned);
        row.style.display = visible ? "" : "none";
        if (visible) {
            visibleCount += 1;
        }
    });
    document.querySelectorAll("[data-filter-group]").forEach((group) => {
        const visible = [...group.querySelectorAll("[data-filter-text]")].some((row) => row.style.display !== "none");
        group.style.display = visible ? "" : "none";
    });
    if (!downloadSearchStatus) {
        return visibleCount;
    }
    if (!cleaned) {
        downloadSearchStatus.textContent = "Search downloaded songs by title.";
        downloadSearchStatus.style.color = "#a9b7c6";
        return visibleCount;
    }
    if (!visibleCount) {
        downloadSearchStatus.textContent = `No downloaded songs found for "${query.trim()}".`;
        downloadSearchStatus.style.color = "#ff6b6b";
        return 0;
    }
    downloadSearchStatus.textContent = `Showing ${visibleCount} song(s) for "${query.trim()}".`;
    downloadSearchStatus.style.color = "#a9b7c6";
    return visibleCount;
}

document.querySelectorAll(".playLocal").forEach((button) => {
    button.addEventListener("click", () => playLocal(button));
});

if (downloadSearchForm && filterInput) {
    downloadSearchForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (downloadSearchBtn) {
            downloadSearchBtn.disabled = true;
            downloadSearchBtn.textContent = "Searching...";
        }
        applyDownloadSearch(filterInput.value);
        if (downloadSearchBtn) {
            downloadSearchBtn.disabled = false;
            downloadSearchBtn.textContent = "Search";
        }
    });
    filterInput.addEventListener("input", () => {
        applyDownloadSearch(filterInput.value);
    });
}
