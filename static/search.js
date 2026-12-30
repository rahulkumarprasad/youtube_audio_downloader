const searchForm = document.getElementById("searchForm");
const searchQuery = document.getElementById("searchQuery");
const searchBtn = document.getElementById("searchBtn");
const searchStatus = document.getElementById("searchStatus");
const searchResults = document.getElementById("searchResults");
const downloadUrlInput = document.getElementById("url");
const downloadCurrentBtn = document.getElementById("downloadCurrentBtn");

let lastResults = [];
let loadingTimer = null;

function setSearchStatus(message, isError = false) {
    searchStatus.textContent = message;
    searchStatus.style.color = isError ? "#ff6b6b" : "#a9b7c6";
}

function escapeHtml(value) {
    return String(value || "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;");
}

function highlightPlaying() {
    const currentIndex = window.getCurrentIndex();
    document.querySelectorAll(".result").forEach((card, index) => {
        card.classList.toggle("playing", index === currentIndex);
    });
}

function scrollToPlayingSong() {
    const card = document.querySelector(".result.playing");
    if (!card) {
        return;
    }
    card.scrollIntoView({ behavior: "smooth", block: "center", inline: "nearest" });
}

function startLoadingTicker() {
    const started = Date.now();
    clearInterval(loadingTimer);
    window.setPlayerStatus("Loading audio from YouTube...");
    loadingTimer = setInterval(() => {
        const seconds = Math.round((Date.now() - started) / 1000);
        window.setPlayerStatus(`Loading audio from YouTube... ${seconds}s`);
    }, 1000);
}

function stopLoadingTicker() {
    clearInterval(loadingTimer);
    loadingTimer = null;
}

function prefetchPlayInfo(item) {
    if (item && item.video_id) {
        fetch(`/play-info/${encodeURIComponent(item.video_id)}`).catch(() => {});
    }
}

async function playResult(item, index = -1) {
    if (!item) {
        window.setPlayerStatus("No song is ready to play.", true);
        return false;
    }
    window.showPlayer();
    startLoadingTicker();
    try {
        const response = await fetch(`/play-info/${encodeURIComponent(item.video_id)}`);
        const payload = await response.json();
        stopLoadingTicker();
        if (!response.ok || !payload.stream_url) {
            window.setPlayerStatus(payload.message || "Could not load audio.", true);
            return false;
        }
        const played = await window.playTrack({
            title: item.title || payload.title,
            src: payload.stream_url,
            index,
            source: "youtube",
            statusText: "Playing audio.",
            onPlay: () => {
                highlightPlaying();
                scrollToPlayingSong();
                prefetchPlayInfo(lastResults[index + 1]);
            },
        });
        return played;
    } catch (error) {
        stopLoadingTicker();
        window.setPlayerStatus(error.message || "Could not play this video.", true);
        return false;
    }
}

async function playSearchResult(index = 0) {
    const item = lastResults[index];
    if (!item) {
        setSearchStatus("Search for a song first, then say Play.", true);
        return false;
    }
    return playResult(item, index);
}

function useResultLink(item) {
    downloadUrlInput.value = item.url;
    downloadUrlInput.dispatchEvent(new Event("input"));
    downloadUrlInput.focus();
}

function downloadResult(item) {
    useResultLink(item);
    document.getElementById("form").requestSubmit();
}

function renderResults(results) {
    lastResults = Array.isArray(results) ? results.slice() : [];
    searchResults.innerHTML = "";
    if (!results.length) {
        setSearchStatus("No songs found.", true);
        return;
    }
    results.forEach((item, index) => {
        const card = document.createElement("div");
        card.className = "result";
        const meta = [item.channel, item.duration_text, item.views_text].filter(Boolean).join(" · ");
        card.innerHTML = `
            <img src="${escapeHtml(item.thumbnail)}" alt="">
            <div>
                <h3>${escapeHtml(item.title)}</h3>
                <div class="meta">${escapeHtml(meta)}</div>
                <div class="actions">
                    <button type="button" class="playBtn">Play</button>
                    <button type="button" class="useBtn secondary">Use this link</button>
                    <button type="button" class="downloadBtn secondary">Download</button>
                    <a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">Open on YouTube</a>
                </div>
            </div>
        `;
        card.querySelector(".playBtn").addEventListener("click", () => playResult(item, index));
        card.querySelector(".useBtn").addEventListener("click", () => useResultLink(item));
        card.querySelector(".downloadBtn").addEventListener("click", () => downloadResult(item));
        searchResults.appendChild(card);
    });
    prefetchPlayInfo(results[0]);
}

async function runYoutubeSearch(query) {
    const cleaned = String(query || "").trim();
    if (!cleaned) {
        setSearchStatus("Enter a search term.", true);
        return false;
    }
    searchQuery.value = cleaned;
    searchBtn.disabled = true;
    searchBtn.textContent = "Searching...";
    setSearchStatus("Searching songs...");
    searchResults.innerHTML = "";
    try {
        const response = await fetch(`/search?q=${encodeURIComponent(cleaned)}&limit=10`);
        const payload = await response.json();
        if (!response.ok) {
            setSearchStatus(payload.message || "Search failed.", true);
            return false;
        }
        setSearchStatus(`Showing ${payload.results.length} song(s) for "${payload.query}".`);
        renderResults(payload.results || []);
        return true;
    } catch (error) {
        setSearchStatus("Network error while searching YouTube.", true);
        return false;
    } finally {
        searchBtn.disabled = false;
        searchBtn.textContent = "Search";
    }
}

searchForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    await runYoutubeSearch(searchQuery.value);
});

if (downloadCurrentBtn) {
    downloadCurrentBtn.addEventListener("click", () => {
        const index = window.getCurrentIndex();
        const item = lastResults[index];
        if (item) {
            downloadResult(item);
        }
    });
}

window.runYoutubeSearch = runYoutubeSearch;
window.playResult = playResult;
window.playSearchResult = playSearchResult;
window.getSearchResults = () => lastResults.slice();
window.getQueueLength = () => lastResults.length;
