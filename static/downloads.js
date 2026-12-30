const downloadSearchForm = document.getElementById("downloadSearchForm");
const filterInput = document.getElementById("downloadFilter");
const downloadSearchBtn = document.getElementById("downloadSearchBtn");
const downloadSearchStatus = document.getElementById("downloadSearchStatus");
const downloadCurrentBtn = document.getElementById("downloadCurrentBtn");

function visiblePlayButtons() {
    return [...document.querySelectorAll(".playLocal")].filter((button) => {
        const row = button.closest(".track-row");
        const group = button.closest("[data-filter-group]");
        return row && row.style.display !== "none" && (!group || group.style.display !== "none");
    });
}

function highlightPlayingRow(button) {
    document.querySelectorAll(".track-row.playing").forEach((row) => {
        row.classList.remove("playing");
    });
    const row = button && button.closest(".track-row");
    if (!row) {
        return;
    }
    row.classList.add("playing");
    row.scrollIntoView({ behavior: "smooth", block: "center", inline: "nearest" });
}

function playLocal(button) {
    const buttons = visiblePlayButtons();
    const index = buttons.indexOf(button);
    const src = button.getAttribute("data-src");
    const title = button.getAttribute("data-title") || "Downloaded song";
    highlightPlayingRow(button);
    return window.playTrack({
        title,
        src,
        index,
        source: "local",
        statusText: `Playing: ${title}`,
        onPlay: () => highlightPlayingRow(button),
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

async function runYoutubeSearch(query) {
    if (filterInput) {
        filterInput.value = query;
    }
    return applyDownloadSearch(query) > 0;
}

async function playSearchResult(index = 0) {
    const buttons = visiblePlayButtons();
    const button = buttons[index];
    if (!button) {
        window.setPlayerStatus("Search downloaded songs first, then say Play.", true);
        return false;
    }
    return playLocal(button);
}

async function playLocalQuery(query) {
    const cleaned = String(query || "").trim();
    if (!cleaned) {
        return false;
    }
    applyDownloadSearch(cleaned);
    const buttons = visiblePlayButtons();
    if (!buttons.length) {
        return false;
    }
    return playLocal(buttons[0]);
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

if (downloadCurrentBtn) {
    downloadCurrentBtn.addEventListener("click", () => {
        const track = window.getCurrentTrack();
        if (track && track.src) {
            window.location.href = `${track.src}?download=1`;
        }
    });
}

window.runYoutubeSearch = runYoutubeSearch;
window.playSearchResult = playSearchResult;
window.playLocalQuery = playLocalQuery;
