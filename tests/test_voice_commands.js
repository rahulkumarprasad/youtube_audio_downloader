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
assertEqual(parseVoiceCommand("play"), { type: "play" }, "play current");
assertEqual(parseVoiceCommand("play it"), { type: "play" }, "play it");
assertEqual(parseVoiceCommand("play first"), { type: "play", index: 0 }, "play first");
assertEqual(parseVoiceCommand("play 2"), { type: "play", index: 1 }, "play second");
assertEqual(parseVoiceCommand("play kabira"), { type: "play", query: "kabira" }, "play query");
assertEqual(parseVoiceCommand("interrupt"), { type: "pause" }, "interrupt");
assertEqual(parseVoiceCommand("pause"), { type: "pause" }, "pause");
assertEqual(parseVoiceCommand("stop the music"), { type: "pause" }, "stop the music");
assertEqual(parseVoiceCommand("please stop"), { type: "pause" }, "please stop");
assertEqual(parseVoiceCommand("kabira stop"), { type: "pause" }, "trailing stop");
assertEqual(parseVoiceCommand("kabira stop", { playing: true }), { type: "ignore" }, "lyric trailing stop ignored while playing");
assertEqual(parseVoiceCommand("the music will stop tonight", { playing: true }), { type: "ignore" }, "lyric line ignored while playing");
assertEqual(parseVoiceCommand("stop", { playing: true }), { type: "pause" }, "stop while playing");
assertEqual(parseVoiceCommand("band", { playing: true }), { type: "ignore" }, "loose band ignored");
assertEqual(parseVoiceCommand("play", { playing: true }), { type: "play" }, "play while playing");
assertEqual(parseVoiceCommand("resume"), { type: "resume" }, "resume");
assertEqual(parseVoiceCommand("next"), { type: "next" }, "next");
assertEqual(parseVoiceCommand("previous"), { type: "previous" }, "previous");
assertEqual(parseVoiceCommand("voice control off"), { type: "sleep" }, "sleep");
assertEqual(parseVoiceCommand("voice control of"), { type: "sleep" }, "sleep misheard of");
assertEqual(parseVoiceCommand("voice control or"), { type: "sleep" }, "sleep misheard or");
assertEqual(parseVoiceCommand("please voice control off"), { type: "sleep" }, "please sleep");
assertEqual(parseVoiceCommand("commands off"), { type: "sleep" }, "commands off");
assertEqual(parseVoiceCommand("kabira voice control of"), { type: "sleep" }, "trailing sleep");
assertEqual(parseVoiceCommand("voice control own"), { type: "wake" }, "wake misheard own");
assertEqual(parseVoiceCommand("search tum hi ho"), { type: "search", query: "tum hi ho", explicit: true }, "explicit search");
assertEqual(parseVoiceCommand("tum hi ho"), { type: "search", query: "tum hi ho", explicit: false }, "implicit search");
assertEqual(parseVoiceCommand("कबीरा"), { type: "search", query: "कबीरा", explicit: false }, "hindi search");
assertEqual(parseVoiceCommand("रोको"), { type: "pause" }, "hindi stop");
assertEqual(parseVoiceCommand("अगला"), { type: "next" }, "hindi next");
assertEqual(parseVoiceCommand("play कबीरा"), { type: "play", query: "कबीरा" }, "play hindi query");

console.log("voice command tests passed");
