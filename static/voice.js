(function () {
const voiceToggle = document.getElementById("voiceToggle");
const voiceStatus = document.getElementById("voiceStatus");
const voicePlayerAudio = document.getElementById("playerAudio");

const SpeechRecognitionApi = window.SpeechRecognition || window.webkitSpeechRecognition;
const CONTROL_TYPES = new Set(["pause", "resume", "next", "previous", "sleep"]);

let micReady = false;
let voiceEnabled = false;
let mediaStream = null;
let audioContext = null;
let analyser = null;
let vad = null;
let animationId = null;
let recognition = null;
let listening = false;
let finalTranscript = "";
let interimTranscript = "";
let commandInFlight = false;
let finalizeTimer = null;
let restoreVolumeTimer = null;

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

function idleStatus() {
    if (voiceEnabled) {
        return playerIsBusy()
            ? "Playing. Speak to lower the volume, then say Stop, Interrupt, Next, Previous, Search, or Play."
            : "Voice control on. Say a song name, Search, Play, Next, Stop, or Voice control off.";
    }
    if (micReady) {
        return "Microphone ready. Say Voice control on.";
    }
    return "Click Voice control to allow the microphone, then say Voice control on.";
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
        if (vad && vad.speaking) {
            return;
        }
        if (typeof window.unduckPlayback === "function") {
            window.unduckPlayback();
        }
    }, delayMs);
}

function stopRecognition() {
    if (!recognition) {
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
    return micReady && voiceEnabled && playerIsBusy() && !commandInFlight;
}

function maybeHandleLiveCommand(heard) {
    const command = window.parseVoiceCommand(heard, { wakeOnly: !voiceEnabled });
    if (CONTROL_TYPES.has(command.type) && (command.type !== "pause" || playerIsBusy() || voiceEnabled)) {
        clearTimeout(finalizeTimer);
        handleVoiceTranscript(heard);
        return true;
    }
    return false;
}

function startRecognition() {
    if (!SpeechRecognitionApi || listening || commandInFlight) {
        return;
    }
    recognition = new SpeechRecognitionApi();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = navigator.language || "en-IN";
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
            setVoiceStatus(`Listening: "${heard}"`);
        }
        maybeHandleLiveCommand(heard);
    };
    recognition.onerror = (event) => {
        if (event.error === "no-speech" || event.error === "aborted") {
            return;
        }
        setVoiceStatus(`Voice recognition error: ${event.error}`, true);
    };
    recognition.onend = () => {
        listening = false;
        recognition = null;
        if (micReady && !commandInFlight && ((vad && vad.speaking) || shouldKeepListening())) {
            startRecognition();
        }
    };
    try {
        recognition.start();
        listening = true;
        setVoiceStatus(playerIsBusy() ? "Listening for Stop, Interrupt, Next, or Search." : "Speech detected. Listening...");
    } catch (error) {
        listening = false;
        setVoiceStatus("Could not start speech recognition.", true);
    }
}

async function playByCommand(command) {
    if (command.query) {
        setVoiceStatus(`Searching and playing "${command.query}"...`);
        const found = await window.runYoutubeSearch(command.query);
        if (!found) {
            return;
        }
        await window.playSearchResult(0);
        return;
    }
    await window.playSearchResult(command.index || 0);
}

async function handleVoiceTranscript(text) {
    const spoken = String(text || "").trim();
    stopRecognition();
    finalTranscript = "";
    interimTranscript = "";
    if (!spoken) {
        restorePlaybackVolume();
        setVoiceStatus(idleStatus());
        return;
    }

    const command = window.parseVoiceCommand(spoken, { wakeOnly: !voiceEnabled });
    if (command.type === "none" || command.type === "ignore") {
        restorePlaybackVolume();
        setVoiceStatus(idleStatus());
        return;
    }
    if (command.type === "search" && !command.explicit && playerIsBusy()) {
        restorePlaybackVolume();
        setVoiceStatus("Still playing. Say Stop, Interrupt, Search [song], or Play.");
        if (shouldKeepListening()) {
            startRecognition();
        }
        return;
    }

    commandInFlight = true;
    try {
        if (command.type === "wake") {
            voiceEnabled = true;
            voiceToggle.textContent = "Voice control on";
            voiceToggle.setAttribute("aria-pressed", "true");
            setVoiceStatus(idleStatus());
            return;
        }
        if (command.type === "sleep") {
            voiceEnabled = false;
            voiceToggle.textContent = "Voice control";
            voiceToggle.setAttribute("aria-pressed", "false");
            restorePlaybackVolume(0);
            setVoiceStatus(idleStatus());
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
            window.pausePlayback();
            await playByCommand(command);
            setVoiceStatus(idleStatus());
            return;
        }
        if (command.type === "search") {
            window.pausePlayback();
            setVoiceStatus(`Searching for "${command.query}"...`);
            await window.runYoutubeSearch(command.query);
            setVoiceStatus(idleStatus());
        }
    } finally {
        commandInFlight = false;
        restorePlaybackVolume();
        if (shouldKeepListening()) {
            startRecognition();
        }
    }
}

function scheduleUtteranceEnd() {
    clearTimeout(finalizeTimer);
    finalizeTimer = setTimeout(() => {
        handleVoiceTranscript(currentTranscript());
    }, 350);
}

function readRms() {
    const samples = new Float32Array(analyser.fftSize);
    analyser.getFloatTimeDomainData(samples);
    let sum = 0;
    for (let i = 0; i < samples.length; i += 1) {
        sum += samples[i] * samples[i];
    }
    return Math.sqrt(sum / samples.length);
}

function monitorVoice() {
    if (!micReady || !analyser || !vad) {
        return;
    }
    if (commandInFlight) {
        animationId = requestAnimationFrame(monitorVoice);
        return;
    }

    if (shouldKeepListening() && !listening) {
        startRecognition();
    }

    const result = vad.process(readRms());
    if (result.event === "speechstart") {
        clearTimeout(finalizeTimer);
        duckForSpeech();
        if (!listening) {
            finalTranscript = "";
            interimTranscript = "";
            startRecognition();
        } else {
            setVoiceStatus(playerIsBusy() ? "Speech detected. Volume lowered so you can be heard." : "Speech detected. Listening...");
        }
    } else if (result.event === "speechend") {
        if (result.valid) {
            setVoiceStatus("Speech ended. Checking command...");
            scheduleUtteranceEnd();
        } else {
            if (!shouldKeepListening()) {
                stopRecognition();
            }
            finalTranscript = "";
            interimTranscript = "";
            restorePlaybackVolume();
            setVoiceStatus(idleStatus());
        }
    }
    animationId = requestAnimationFrame(monitorVoice);
}

async function prepareMicrophone() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setVoiceStatus("This browser cannot access the microphone.", true);
        return;
    }
    if (!SpeechRecognitionApi) {
        setVoiceStatus("Voice commands need Chrome or Edge.", true);
        return;
    }
    if (!window.VoiceActivityDetector || !window.runYoutubeSearch || !window.parseVoiceCommand) {
        setVoiceStatus("Voice control failed to load.", true);
        return;
    }

    mediaStream = await navigator.mediaDevices.getUserMedia({
        audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
        },
    });
    audioContext = new AudioContext();
    if (audioContext.state === "suspended") {
        await audioContext.resume();
    }
    const source = audioContext.createMediaStreamSource(mediaStream);
    analyser = audioContext.createAnalyser();
    analyser.fftSize = 2048;
    source.connect(analyser);
    vad = new window.VoiceActivityDetector();
    micReady = true;
    voiceEnabled = false;
    voiceToggle.textContent = "Voice control";
    voiceToggle.setAttribute("aria-pressed", "false");
    setVoiceStatus(idleStatus());
    monitorVoice();
}

function disableMicrophone() {
    micReady = false;
    voiceEnabled = false;
    clearTimeout(finalizeTimer);
    clearTimeout(restoreVolumeTimer);
    stopRecognition();
    if (typeof window.unduckPlayback === "function") {
        window.unduckPlayback();
    }
    if (animationId) {
        cancelAnimationFrame(animationId);
        animationId = null;
    }
    if (mediaStream) {
        mediaStream.getTracks().forEach((track) => track.stop());
        mediaStream = null;
    }
    if (audioContext) {
        audioContext.close();
        audioContext = null;
    }
    analyser = null;
    vad = null;
    voiceToggle.textContent = "Voice control";
    voiceToggle.setAttribute("aria-pressed", "false");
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

window.handleVoiceTranscript = handleVoiceTranscript;
})();
