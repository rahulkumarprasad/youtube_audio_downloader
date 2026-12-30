(function () {
const playerBox = document.getElementById("playerBox");
const playerTitle = document.getElementById("playerTitle");
const playerStatus = document.getElementById("playerStatus");
const playerAudio = document.getElementById("playerAudio");
const prevBtn = document.getElementById("prevBtn");
const nextBtn = document.getElementById("nextBtn");
const shuffleBtn = document.getElementById("shuffleBtn");
const repeatBtn = document.getElementById("repeatBtn");
const volumeSlider = document.getElementById("playerVolume");

let currentIndex = -1;
let currentTrack = null;
let ducked = false;
let volumeBeforeDuck = 1;
const DUCK_VOLUME = 0.1;
const REPEAT_MODES = ["off", "all", "one"];

function readStoredVolume() {
    if (localStorage.getItem("playerVolumeVersion") !== "2") {
        localStorage.setItem("playerVolume", "1");
        localStorage.setItem("playerVolumeVersion", "2");
        return 1;
    }
    const raw = localStorage.getItem("playerVolume");
    if (raw === null || raw === "") {
        return 1;
    }
    const stored = Number(raw);
    if (Number.isFinite(stored)) {
        return Math.min(1, Math.max(0, stored));
    }
    return 1;
}

let preferredVolume = readStoredVolume();
let shuffleOn = localStorage.getItem("playerShuffle") === "1";
let repeatMode = REPEAT_MODES.includes(localStorage.getItem("playerRepeat"))
    ? localStorage.getItem("playerRepeat")
    : "off";

function setPlayerStatus(message, isError = false) {
    if (!playerStatus) {
        return;
    }
    playerStatus.textContent = message;
    playerStatus.style.color = isError ? "#ff6b6b" : "#a9b7c6";
}

function showPlayer() {
    if (playerBox) {
        playerBox.classList.add("visible");
    }
}

function applyVolume(value) {
    preferredVolume = Math.min(1, Math.max(0, Number(value) || 0));
    localStorage.setItem("playerVolume", String(preferredVolume));
    if (volumeSlider) {
        volumeSlider.value = String(preferredVolume);
    }
    if (playerAudio && !ducked) {
        playerAudio.volume = preferredVolume;
    }
}

function refreshModeButtons() {
    if (shuffleBtn) {
        shuffleBtn.setAttribute("aria-pressed", shuffleOn ? "true" : "false");
        shuffleBtn.textContent = shuffleOn ? "Shuffle on" : "Shuffle";
    }
    if (repeatBtn) {
        const labels = { off: "Repeat off", all: "Repeat all", one: "Repeat one" };
        repeatBtn.textContent = labels[repeatMode] || "Repeat off";
        repeatBtn.setAttribute("aria-pressed", repeatMode === "off" ? "false" : "true");
    }
}

function queueLength() {
    if (typeof window.getQueueLength === "function") {
        return window.getQueueLength();
    }
    return 0;
}

function updateMediaSession(title) {
    if (!navigator.mediaSession) {
        return;
    }
    navigator.mediaSession.metadata = new MediaMetadata({
        title: title || "YouTube Audio Downloader",
        artist: "YouTube Audio Downloader",
    });
    navigator.mediaSession.setActionHandler("play", () => {
        resumePlayback();
    });
    navigator.mediaSession.setActionHandler("pause", () => {
        pausePlayback();
    });
    navigator.mediaSession.setActionHandler("previoustrack", () => {
        playPreviousResult();
    });
    navigator.mediaSession.setActionHandler("nexttrack", () => {
        playNextResult();
    });
}

async function playTrack(track) {
    if (!playerAudio || !track || !track.src) {
        setPlayerStatus("No song is ready to play.", true);
        return false;
    }
    currentTrack = track;
    currentIndex = typeof track.index === "number" ? track.index : currentIndex;
    showPlayer();
    if (playerTitle) {
        playerTitle.textContent = track.title || "Song";
    }
    setPlayerStatus(track.loadingText || "Loading audio...");
    playerAudio.pause();
    playerAudio.src = track.src;
    unduckPlayback();
    playerAudio.volume = preferredVolume;
    try {
        await playerAudio.play();
        updateMediaSession(track.title);
        setPlayerStatus(track.statusText || "Playing audio.");
        if (typeof track.onPlay === "function") {
            track.onPlay(track);
        }
        return true;
    } catch (error) {
        setPlayerStatus("Could not play this song.", true);
        return false;
    }
}

function duckPlayback() {
    if (!playerAudio || playerAudio.paused || playerAudio.ended) {
        return false;
    }
    if (!ducked) {
        volumeBeforeDuck = playerAudio.volume > 0 ? playerAudio.volume : preferredVolume;
        ducked = true;
    }
    playerAudio.volume = Math.min(DUCK_VOLUME, preferredVolume || DUCK_VOLUME);
    return true;
}

function unduckPlayback() {
    if (!ducked || !playerAudio) {
        return;
    }
    playerAudio.volume = volumeBeforeDuck || preferredVolume;
    ducked = false;
}

function pausePlayback() {
    unduckPlayback();
    if (playerAudio) {
        playerAudio.pause();
    }
    if (playerBox && playerBox.classList.contains("visible")) {
        setPlayerStatus("Paused.");
    }
}

async function resumePlayback() {
    if (!playerAudio || !playerAudio.src) {
        if (currentIndex >= 0 && typeof window.playSearchResult === "function") {
            return window.playSearchResult(currentIndex);
        }
        setPlayerStatus("No song is ready to resume.", true);
        return false;
    }
    showPlayer();
    unduckPlayback();
    try {
        await playerAudio.play();
        setPlayerStatus(currentTrack && currentTrack.statusText ? currentTrack.statusText : "Playing audio.");
        return true;
    } catch (error) {
        setPlayerStatus("Could not resume this song.", true);
        return false;
    }
}

function nextQueueIndex() {
    const length = queueLength();
    if (!length) {
        return currentIndex + 1;
    }
    if (shuffleOn && length > 1) {
        let next = currentIndex;
        while (next === currentIndex) {
            next = Math.floor(Math.random() * length);
        }
        return next;
    }
    if (currentIndex + 1 < length) {
        return currentIndex + 1;
    }
    if (repeatMode === "all") {
        return 0;
    }
    return -1;
}

async function playNextResult() {
    if (repeatMode === "one" && currentTrack) {
        return playTrack({ ...currentTrack, index: currentIndex });
    }
    if (typeof window.playSearchResult !== "function") {
        return false;
    }
    const nextIndex = nextQueueIndex();
    if (nextIndex < 0) {
        setPlayerStatus("End of queue.");
        return false;
    }
    return window.playSearchResult(nextIndex);
}

async function playPreviousResult() {
    if (typeof window.playSearchResult !== "function") {
        return false;
    }
    if (shuffleOn && queueLength() > 1) {
        return playNextResult();
    }
    if (currentIndex <= 0) {
        if (repeatMode === "all" && queueLength() > 0) {
            return window.playSearchResult(queueLength() - 1);
        }
        setPlayerStatus("No previous song.", true);
        return false;
    }
    return window.playSearchResult(currentIndex - 1);
}

if (prevBtn) {
    prevBtn.addEventListener("click", () => playPreviousResult());
}
if (nextBtn) {
    nextBtn.addEventListener("click", () => playNextResult());
}
if (shuffleBtn) {
    shuffleBtn.addEventListener("click", () => {
        shuffleOn = !shuffleOn;
        localStorage.setItem("playerShuffle", shuffleOn ? "1" : "0");
        refreshModeButtons();
    });
}
if (repeatBtn) {
    repeatBtn.addEventListener("click", () => {
        const index = REPEAT_MODES.indexOf(repeatMode);
        repeatMode = REPEAT_MODES[(index + 1) % REPEAT_MODES.length];
        localStorage.setItem("playerRepeat", repeatMode);
        refreshModeButtons();
    });
}
if (volumeSlider) {
    volumeSlider.value = String(preferredVolume);
    volumeSlider.addEventListener("input", () => applyVolume(volumeSlider.value));
}
if (playerAudio) {
    playerAudio.volume = preferredVolume;
    playerAudio.addEventListener("volumechange", () => {
        if (!ducked) {
            applyVolume(playerAudio.volume);
        }
    });
    playerAudio.addEventListener("ended", () => {
        playNextResult();
    });
}

refreshModeButtons();

window.playTrack = playTrack;
window.pausePlayback = pausePlayback;
window.resumePlayback = resumePlayback;
window.duckPlayback = duckPlayback;
window.unduckPlayback = unduckPlayback;
window.playNextResult = playNextResult;
window.playPreviousResult = playPreviousResult;
window.getCurrentIndex = () => currentIndex;
window.getCurrentTrack = () => currentTrack;
window.setPlayerStatus = setPlayerStatus;
window.showPlayer = showPlayer;
})();
