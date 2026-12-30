(function () {
const voiceToggle = document.getElementById("voiceToggle");
const voiceOverride = document.getElementById("voiceOverride");
const voiceLang = document.getElementById("voiceLang");
const voiceStatus = document.getElementById("voiceStatus");
const voicePlayerAudio = document.getElementById("playerAudio");

const SpeechRecognitionApi = window.SpeechRecognition || window.webkitSpeechRecognition;
const CONTROL_TYPES = new Set(["wake", "pause", "resume", "next", "previous", "sleep"]);

let micReady = false;
let voiceEnabled = false;
let recognition = null;
let listening = false;
let finalTranscript = "";
let interimTranscript = "";
let commandInFlight = false;
let finalizeTimer = null;
let restoreVolumeTimer = null;
let restartTimer = null;
let wakeLock = null;

function defaultVoiceLang() {
    const stored = localStorage.getItem("voiceLang");
    if (stored === "hi-IN" || stored === "en-IN") {
        return stored;
    }
    return /^hi\b/i.test(String(navigator.language || "")) ? "hi-IN" : "en-IN";
}

function speechRecognitionLang() {
    if (voiceLang && (voiceLang.value === "hi-IN" || voiceLang.value === "en-IN")) {
        return voiceLang.value;
    }
    return defaultVoiceLang();
}

function applyVoiceLang() {
    const lang = defaultVoiceLang();
    if (voiceLang) {
        voiceLang.value = lang;
    }
    localStorage.setItem("voiceLang", lang);
}

function setVoiceStatus(message, isError = false) {
    voiceStatus.textContent = message;
    voiceStatus.style.color = isError ? "#ff6b6b" : "#a9b7c6";
}

function playerIsBusy() {
    return Boolean(voicePlayerAudio && !voicePlayerAudio.paused && !voicePlayerAudio.ended);
}

function currentTranscript() {
    return `${finalTranscript} ${interimTranscript}`.replace(/\s+/g, " ").trim();
}

function refreshVoiceButtons() {
    voiceToggle.textContent = micReady ? "Stop voice" : "Voice control";
    voiceToggle.setAttribute("aria-pressed", micReady ? "true" : "false");
    if (voiceOverride) {
        voiceOverride.textContent = voiceEnabled ? "Commands off" : "Commands on";
        voiceOverride.setAttribute("aria-pressed", voiceEnabled ? "true" : "false");
    }
}

function idleStatus() {
    if (!micReady) {
        return "Tap Voice control, allow the microphone, then say Voice control on.";
    }
    if (voiceEnabled) {
        return playerIsBusy()
            ? "Listening. Say Stop, Interrupt, Next, Previous, Search, Play, or Voice control off."
            : "Listening. Say a song name, Play, Next, Stop, or Voice control off.";
    }
    return "Microphone on. Say Voice control on, or tap Commands on.";
}

function duckForSpeech() {
    clearTimeout(restoreVolumeTimer);
    if (typeof window.duckPlayback === "function") {
        window.duckPlayback();
    }
}

function restorePlaybackVolume(delayMs = 250) {
    clearTimeout(restoreVolumeTimer);
    restoreVolumeTimer = setTimeout(() => {
        if (typeof window.unduckPlayback === "function") {
            window.unduckPlayback();
        }
    }, delayMs);
}

function stopRecognition() {
    clearTimeout(restartTimer);
    clearTimeout(finalizeTimer);
    if (!recognition) {
        listening = false;
        return;
    }
    try {
        recognition.onresult = null;
        recognition.onerror = null;
        recognition.onend = null;
        recognition.stop();
    } catch (error) {
        // Recognition may already be stopped.
    }
    recognition = null;
    listening = false;
}

function shouldKeepListening() {
    return micReady && !commandInFlight && document.visibilityState !== "hidden";
}

async function requestWakeLock() {
    if (!navigator.wakeLock || wakeLock) {
        return;
    }
    try {
        wakeLock = await navigator.wakeLock.request("screen");
        wakeLock.addEventListener("release", () => {
            wakeLock = null;
        });
    } catch (error) {
        wakeLock = null;
    }
}

async function releaseWakeLock() {
    if (!wakeLock) {
        return;
    }
    try {
        await wakeLock.release();
    } catch (error) {
        // The lock may already be released by the browser.
    }
    wakeLock = null;
}

async function playLocalIfAvailable(query) {
    if (typeof window.playLocalQuery !== "function") {
        return false;
    }
    return window.playLocalQuery(query);
}

function scheduleRecognitionRestart() {
    if (!shouldKeepListening()) {
        return;
    }
    clearTimeout(restartTimer);
    restartTimer = setTimeout(() => {
        if (!listening && shouldKeepListening()) {
            startRecognition();
        }
    }, 300);
}

function scheduleUtteranceEnd() {
    clearTimeout(finalizeTimer);
    finalizeTimer = setTimeout(() => {
        const heard = currentTranscript();
        if (heard) {
            handleVoiceTranscript(heard);
        }
    }, 700);
}

function maybeHandleLiveCommand(heard) {
    const command = window.parseVoiceCommand(heard, {
        wakeOnly: !voiceEnabled,
        playing: playerIsBusy(),
    });
    if (!CONTROL_TYPES.has(command.type)) {
        return false;
    }
    if (playerIsBusy() && heard.split(/\s+/).length > 4) {
        return false;
    }
    handleVoiceTranscript(heard);
    return true;
}

function startRecognition() {
    if (!SpeechRecognitionApi || listening || commandInFlight || !micReady) {
        return;
    }
    recognition = new SpeechRecognitionApi();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;
    recognition.lang = speechRecognitionLang();
    recognition.onresult = (event) => {
        let interim = "";
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
            const piece = event.results[i][0].transcript;
            if (event.results[i].isFinal) {
                finalTranscript = `${finalTranscript} ${piece}`.trim();
            } else {
                interim += piece;
            }
        }
        interimTranscript = interim.trim();
        const heard = currentTranscript();
        if (heard) {
            if (!playerIsBusy() || heard.split(/\s+/).length <= 4) {
                duckForSpeech();
            }
            setVoiceStatus(`Heard: "${heard}"`);
            if (!maybeHandleLiveCommand(heard)) {
                scheduleUtteranceEnd();
            }
        }
    };
    recognition.onerror = (event) => {
        if (event.error === "no-speech" || event.error === "aborted") {
            return;
        }
        if (event.error === "not-allowed" || event.error === "service-not-allowed") {
            setVoiceStatus("Microphone permission is required for voice commands.", true);
            return;
        }
        if (event.error === "audio-capture") {
            setVoiceStatus("The microphone is busy. Close other apps using the mic and tap Voice control again.", true);
            return;
        }
        if (event.error === "network") {
            setVoiceStatus("Speech recognition needs internet. Check the connection and tap Voice control again.", true);
            return;
        }
        setVoiceStatus(`Voice recognition error: ${event.error}`, true);
    };
    recognition.onend = () => {
        listening = false;
        recognition = null;
        const heard = currentTranscript();
        if (heard && !commandInFlight) {
            handleVoiceTranscript(heard);
            return;
        }
        scheduleRecognitionRestart();
    };
    try {
        recognition.start();
        listening = true;
        setVoiceStatus(voiceEnabled ? "Listening... Speak now." : "Microphone on. Say Voice control on, or tap Commands on.");
    } catch (error) {
        listening = false;
        recognition = null;
        setVoiceStatus("Could not start speech recognition. Tap Voice control again.", true);
        scheduleRecognitionRestart();
    }
}

async function playByCommand(command) {
    if (command.query) {
        setVoiceStatus(`Looking for "${command.query}"...`);
        if (await playLocalIfAvailable(command.query)) {
            setVoiceStatus(`Playing "${command.query}" from downloads.`);
            return;
        }
        const found = await window.runYoutubeSearch(command.query);
        if (!found) {
            return;
        }
        await window.playSearchResult(0);
        return;
    }
    if (typeof command.index === "number") {
        await window.playSearchResult(command.index);
        return;
    }
    const resumed = await window.resumePlayback();
    if (!resumed) {
        await window.playSearchResult(0);
    }
}

function enableVoiceCommands() {
    voiceEnabled = true;
    refreshVoiceButtons();
    setVoiceStatus(idleStatus());
}

function disableVoiceCommands() {
    voiceEnabled = false;
    refreshVoiceButtons();
    restorePlaybackVolume();
    setVoiceStatus(idleStatus());
}

async function handleVoiceTranscript(text) {
    const spoken = String(text || "").trim();
    stopRecognition();
    finalTranscript = "";
    interimTranscript = "";
    if (!spoken) {
        restorePlaybackVolume();
        setVoiceStatus(idleStatus());
        scheduleRecognitionRestart();
        return;
    }

    const command = window.parseVoiceCommand(spoken, {
        wakeOnly: !voiceEnabled,
        playing: playerIsBusy(),
    });
    if (command.type === "none" || command.type === "ignore") {
        restorePlaybackVolume();
        setVoiceStatus(voiceEnabled
            ? `Could not use "${spoken}". Try a song name, Play, or Stop.`
            : `Heard "${spoken}". Say Voice control on, or tap Commands on.`);
        scheduleRecognitionRestart();
        return;
    }
    if (command.type === "search" && !command.explicit && playerIsBusy()) {
        restorePlaybackVolume();
        setVoiceStatus("Still playing. Say Stop, Interrupt, Search [song], or Play.");
        scheduleRecognitionRestart();
        return;
    }

    commandInFlight = true;
    try {
        if (command.type === "wake") {
            enableVoiceCommands();
            return;
        }
        if (command.type === "sleep") {
            disableVoiceCommands();
            return;
        }
        if (command.type === "pause") {
            window.pausePlayback();
            setVoiceStatus("Playback interrupted. Say Resume, Play, or Search.");
            return;
        }
        if (command.type === "resume") {
            await window.resumePlayback();
            setVoiceStatus(idleStatus());
            return;
        }
        if (command.type === "next") {
            await window.playNextResult();
            setVoiceStatus(idleStatus());
            return;
        }
        if (command.type === "previous") {
            await window.playPreviousResult();
            setVoiceStatus(idleStatus());
            return;
        }
        if (command.type === "play") {
            if (!(playerIsBusy() && !command.query && typeof command.index !== "number")) {
                window.pausePlayback();
            }
            await playByCommand(command);
            setVoiceStatus(idleStatus());
            return;
        }
        if (command.type === "search") {
            window.pausePlayback();
            if (!command.explicit && await playLocalIfAvailable(command.query)) {
                setVoiceStatus(`Playing "${command.query}" from downloads.`);
                return;
            }
            setVoiceStatus(`Searching for "${command.query}"...`);
            const found = await window.runYoutubeSearch(command.query);
            if (!found && await playLocalIfAvailable(command.query)) {
                setVoiceStatus(`Playing "${command.query}" from downloads.`);
                return;
            }
            setVoiceStatus(`Showing songs for "${command.query}". Say Play or a song name.`);
        }
    } finally {
        commandInFlight = false;
        restorePlaybackVolume();
        scheduleRecognitionRestart();
    }
}

async function prepareMicrophone() {
    if (!window.isSecureContext) {
        setVoiceStatus("Voice commands need HTTPS or localhost.", true);
        return false;
    }
    if (!SpeechRecognitionApi) {
        setVoiceStatus("Voice commands need Chrome. This browser cannot recognize speech.", true);
        return false;
    }
    if (!window.parseVoiceCommand || !window.runYoutubeSearch) {
        setVoiceStatus("Voice control failed to load.", true);
        return false;
    }

    micReady = true;
    voiceEnabled = false;
    refreshVoiceButtons();
    await requestWakeLock();
    setVoiceStatus("Microphone on. Say Voice control on, or tap Commands on. Keep this screen on.");
    startRecognition();
    return true;
}

function disableMicrophone() {
    micReady = false;
    voiceEnabled = false;
    clearTimeout(finalizeTimer);
    clearTimeout(restoreVolumeTimer);
    clearTimeout(restartTimer);
    stopRecognition();
    releaseWakeLock();
    if (typeof window.unduckPlayback === "function") {
        window.unduckPlayback();
    }
    refreshVoiceButtons();
    setVoiceStatus("Voice control off.");
}

voiceToggle.addEventListener("click", async () => {
    if (micReady) {
        disableMicrophone();
        return;
    }
    try {
        await prepareMicrophone();
    } catch (error) {
        disableMicrophone();
        setVoiceStatus("Microphone permission is required for voice commands.", true);
    }
});

if (voiceOverride) {
    voiceOverride.addEventListener("click", async () => {
        try {
            if (!micReady) {
                const started = await prepareMicrophone();
                if (!started) {
                    return;
                }
            }
            if (voiceEnabled) {
                disableVoiceCommands();
            } else {
                enableVoiceCommands();
            }
            if (!listening) {
                startRecognition();
            }
        } catch (error) {
            disableMicrophone();
            setVoiceStatus("Microphone permission is required for voice commands.", true);
        }
    });
}

document.addEventListener("visibilitychange", async () => {
    if (document.visibilityState !== "visible" || !micReady) {
        return;
    }
    await requestWakeLock();
    setVoiceStatus(idleStatus());
    scheduleRecognitionRestart();
});

window.addEventListener("pageshow", () => {
    if (micReady) {
        scheduleRecognitionRestart();
    }
});

if (voiceLang) {
    applyVoiceLang();
    voiceLang.addEventListener("change", () => {
        localStorage.setItem("voiceLang", voiceLang.value);
        if (micReady) {
            stopRecognition();
            setVoiceStatus(`Voice language set to ${voiceLang.value === "hi-IN" ? "Hindi" : "English"}.`);
            scheduleRecognitionRestart();
        }
    });
}

refreshVoiceButtons();
setVoiceStatus(idleStatus());
window.handleVoiceTranscript = handleVoiceTranscript;
})();
