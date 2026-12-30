(function () {
const playerBox = document.getElementById("playerBox");
const playerTitle = document.getElementById("playerTitle");
const playerStatus = document.getElementById("playerStatus");
const playerAudio = document.getElementById("playerAudio");
const prevBtn = document.getElementById("prevBtn");
const nextBtn = document.getElementById("nextBtn");

let currentIndex = -1;
let currentTrack = null;
let ducked = false;
let volumeBeforeDuck = 1;
const DUCK_VOLUME = 0.1;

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
    playerAudio.volume = 1;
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
        volumeBeforeDuck = playerAudio.volume > 0 ? playerAudio.volume : 1;
        ducked = true;
    }
    playerAudio.volume = DUCK_VOLUME;
    return true;
}

function unduckPlayback() {
    if (!ducked || !playerAudio) {
        return;
    }
    playerAudio.volume = volumeBeforeDuck || 1;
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

async function playNextResult() {
    if (typeof window.playSearchResult !== "function") {
        return false;
    }
    return window.playSearchResult(currentIndex + 1);
}

async function playPreviousResult() {
    if (currentIndex <= 0 || typeof window.playSearchResult !== "function") {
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
if (playerAudio) {
    playerAudio.addEventListener("ended", () => {
        playNextResult();
    });
}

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
