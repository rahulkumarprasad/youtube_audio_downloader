const filterInput = document.getElementById("downloadFilter");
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

document.querySelectorAll(".playLocal").forEach((button) => {
    button.addEventListener("click", () => playLocal(button));
});

if (filterInput) {
    filterInput.addEventListener("input", () => {
        const query = filterInput.value.trim().toLowerCase();
        document.querySelectorAll("[data-filter-text]").forEach((row) => {
            const text = (row.getAttribute("data-filter-text") || "").toLowerCase();
            row.style.display = !query || text.includes(query) ? "" : "none";
        });
        document.querySelectorAll("[data-filter-group]").forEach((group) => {
            const visible = [...group.querySelectorAll("[data-filter-text]")].some((row) => row.style.display !== "none");
            group.style.display = visible ? "" : "none";
        });
    });
}
