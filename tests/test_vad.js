const fs = require("fs");
const path = require("path");
const vm = require("vm");

const source = fs.readFileSync(path.join(__dirname, "..", "static", "vad.js"), "utf8");
const context = { window: {} };
vm.createContext(context);
vm.runInContext(source, context);

const VoiceActivityDetector = context.window.VoiceActivityDetector;
if (!VoiceActivityDetector) {
    throw new Error("VoiceActivityDetector was not exported.");
}

function feed(detector, level, frames) {
    let last = null;
    for (let i = 0; i < frames; i += 1) {
        last = detector.process(level);
    }
    return last;
}

const detector = new VoiceActivityDetector({
    startThreshold: 0.02,
    endThreshold: 0.01,
    startFrames: 3,
    hangoverFrames: 4,
    minSpeechFrames: 3,
    noiseFloor: 0.005,
});

feed(detector, 0.004, 8);
if (detector.speaking) {
    throw new Error("Silence should not trigger VAD.");
}

const start = feed(detector, 0.08, 3);
if (start.event !== "speechstart" || !detector.speaking) {
    throw new Error("Loud frames should start speech detection.");
}

feed(detector, 0.07, 4);
const end = feed(detector, 0.003, 4);
if (end.event !== "speechend" || !end.valid) {
    throw new Error("Silence after speech should end a valid utterance.");
}

const shortDetector = new VoiceActivityDetector({
    startThreshold: 0.02,
    endThreshold: 0.01,
    startFrames: 3,
    hangoverFrames: 3,
    minSpeechFrames: 8,
    noiseFloor: 0.005,
});
feed(shortDetector, 0.08, 3);
const shortEnd = feed(shortDetector, 0.002, 3);
if (shortEnd.event !== "speechend" || shortEnd.valid) {
    throw new Error("Very short blips should be ignored.");
}

console.log("vad tests passed");
