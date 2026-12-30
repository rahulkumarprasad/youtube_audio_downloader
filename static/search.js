const searchForm = document.getElementById("searchForm");
const searchQuery = document.getElementById("searchQuery");
const searchBtn = document.getElementById("searchBtn");
const searchStatus = document.getElementById("searchStatus");
const searchResults = document.getElementById("searchResults");
const playerBox = document.getElementById("playerBox");
const playerTitle = document.getElementById("playerTitle");
const playerStatus = document.getElementById("playerStatus");
const playerAudio = document.getElementById("playerAudio");
const downloadUrlInput = document.getElementById("url");
const prevBtn = document.getElementById("prevBtn");
const nextBtn = document.getElementById("nextBtn");
const downloadCurrentBtn = document.getElementById("downloadCurrentBtn");

let lastResults = [];
let currentIndex = -1;
let currentItem = null;
let loadingTimer = null;
let ducked = false;
let volumeBeforeDuck = 1;
const DUCK_VOLUME = 0.1;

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

function setPlayerStatus(message, isError = false) {
    playerStatus.textContent = message;
    playerStatus.style.color = isError ? "#ff6b6b" : "#a9b7c6";
}

function showPlayer() {
    playerBox.classList.add("visible");
}

function highlightPlaying() {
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
    setPlayerStatus("Loading audio from YouTube...");
    loadingTimer = setInterval(() => {
        const seconds = Math.round((Date.now() - started) / 1000);
        setPlayerStatus(`Loading audio from YouTube... ${seconds}s`);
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
        setPlayerStatus("No song is ready to play.", true);
        return false;
    }
    currentItem = item;
    currentIndex = index;
    showPlayer();
    highlightPlaying();
    scrollToPlayingSong();
    playerTitle.textContent = item.title;
    startLoadingTicker();
    playerAudio.pause();
    playerAudio.removeAttribute("src");
    playerAudio.load();
    try {
        const response = await fetch(`/play-info/${encodeURIComponent(item.video_id)}`);
        const payload = await response.json();
        if (!response.ok) {
            stopLoadingTicker();
            setPlayerStatus(payload.message || "Could not load audio.", true);
            return false;
        }
        unduckPlayback();
        playerAudio.volume = 1;
        playerAudio.src = payload.stream_url;
        await playerAudio.play();
        stopLoadingTicker();
        setPlayerStatus("Playing audio.");
        prefetchPlayInfo(lastResults[currentIndex + 1]);
        return true;
    } catch (error) {
        stopLoadingTicker();
        setPlayerStatus("Could not play this video.", true);
        return false;
    }
}

function duckPlayback() {
    if (!playerAudio || playerAudio.paused || playerAudio.ended) {
        return false;
    }
    if (!ducked) {
        volumeBeforeDuck = playerAudio.volume > 0 ? playerAudio.volume : 1;
        ducked = true;
    }
    playerAudio.volume = DUCK_VOLUME;
    return true;
}

function unduckPlayback() {
    if (!ducked) {
        return;
    }
    playerAudio.volume = volumeBeforeDuck || 1;
    ducked = false;
}

function pausePlayback() {
    unduckPlayback();
    playerAudio.pause();
    if (playerBox.classList.contains("visible")) {
        setPlayerStatus("Paused.");
    }
}

async function resumePlayback() {
    if (!playerAudio.src) {
        setPlayerStatus("No song is ready to resume.", true);
        return false;
    }
    showPlayer();
    highlightPlaying();
    scrollToPlayingSong();
    unduckPlayback();
    try {
        await playerAudio.play();
        setPlayerStatus("Playing audio.");
        return true;
    } catch (error) {
        setPlayerStatus("Could not resume this song.", true);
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

async function playNextResult() {
    if (currentIndex + 1 >= lastResults.length) {
        setPlayerStatus("No next song in these results.", true);
        return false;
    }
    return playSearchResult(currentIndex + 1);
}

async function playPreviousResult() {
    if (currentIndex <= 0) {
        setPlayerStatus("No previous song in these results.", true);
        return false;
    }
    return playSearchResult(currentIndex - 1);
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
    currentIndex = -1;
    searchResults.innerHTML = "";
    if (!results.length) {
        setSearchStatus("No YouTube results found.", true);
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
    setSearchStatus("Searching YouTube...");
    searchResults.innerHTML = "";
    try {
        const response = await fetch(`/search?q=${encodeURIComponent(cleaned)}&limit=10`);
        const payload = await response.json();
        if (!response.ok) {
            setSearchStatus(payload.message || "Search failed.", true);
            return false;
        }
        setSearchStatus(`Showing ${payload.results.length} result(s) for "${payload.query}".`);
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

prevBtn.addEventListener("click", () => playPreviousResult());
nextBtn.addEventListener("click", () => playNextResult());
downloadCurrentBtn.addEventListener("click", () => {
    if (currentItem) {
        downloadResult(currentItem);
    }
});
playerAudio.addEventListener("ended", () => {
    playNextResult();
});

window.runYoutubeSearch = runYoutubeSearch;
window.playResult = playResult;
window.playSearchResult = playSearchResult;
window.playNextResult = playNextResult;
window.playPreviousResult = playPreviousResult;
window.pausePlayback = pausePlayback;
window.resumePlayback = resumePlayback;
window.duckPlayback = duckPlayback;
window.unduckPlayback = unduckPlayback;
window.getSearchResults = () => lastResults.slice();
