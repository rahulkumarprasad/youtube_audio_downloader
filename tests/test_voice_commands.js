const fs = require("fs");
const path = require("path");
const vm = require("vm");

const source = fs.readFileSync(path.join(__dirname, "..", "static", "voice_commands.js"), "utf8");
const context = { window: {} };
vm.createContext(context);
vm.runInContext(source, context);

const parseVoiceCommand = context.window.parseVoiceCommand;
if (!parseVoiceCommand) {
    throw new Error("parseVoiceCommand was not exported.");
}

function assertEqual(actual, expected, label) {
    const left = JSON.stringify(actual);
    const right = JSON.stringify(expected);
    if (left !== right) {
        throw new Error(`${label}: expected ${right}, got ${left}`);
    }
}

assertEqual(parseVoiceCommand("Voice control on"), { type: "wake" }, "wake");
assertEqual(parseVoiceCommand("tum hi ho", { wakeOnly: true }), { type: "ignore" }, "wake only");
assertEqual(parseVoiceCommand("search tum hi ho"), { type: "search", query: "tum hi ho", explicit: true }, "search");
assertEqual(parseVoiceCommand("play"), { type: "play", index: 0 }, "play first");
assertEqual(parseVoiceCommand("play 2"), { type: "play", index: 1 }, "play second");
assertEqual(parseVoiceCommand("play kabira"), { type: "play", query: "kabira" }, "play query");
assertEqual(parseVoiceCommand("interrupt"), { type: "pause" }, "interrupt");
assertEqual(parseVoiceCommand("pause"), { type: "pause" }, "pause");
assertEqual(parseVoiceCommand("stop the music"), { type: "pause" }, "stop the music");
assertEqual(parseVoiceCommand("please stop"), { type: "pause" }, "please stop");
assertEqual(parseVoiceCommand("kabira stop"), { type: "pause" }, "trailing stop");
assertEqual(parseVoiceCommand("resume"), { type: "resume" }, "resume");
assertEqual(parseVoiceCommand("next"), { type: "next" }, "next");
assertEqual(parseVoiceCommand("previous"), { type: "previous" }, "previous");
assertEqual(parseVoiceCommand("voice control off"), { type: "sleep" }, "sleep");
assertEqual(parseVoiceCommand("search tum hi ho"), { type: "search", query: "tum hi ho", explicit: true }, "explicit search");
assertEqual(parseVoiceCommand("tum hi ho"), { type: "search", query: "tum hi ho", explicit: false }, "implicit search");

console.log("voice command tests passed");
