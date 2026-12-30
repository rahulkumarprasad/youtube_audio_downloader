(function () {
    function normalize(text) {
        return String(text || "")
            .toLowerCase()
            .replace(/[^\w\s]/g, " ")
            .replace(/\s+/g, " ")
            .trim();
    }

    function parseControlCommand(spoken) {
        if (/^(voice control on|start voice control|start voice|turn on voice control|turn on voice|hey youtube)$/.test(spoken)) {
            return { type: "wake" };
        }
        if (/^(voice control off|stop listening|turn off voice control|turn off voice)$/.test(spoken)) {
            return { type: "sleep" };
        }
        if (/^(please |kindly |can you |could you )?(stop|pause|interrupt|halt)( it| this| that| now| song| music| playing| playback| the song| the music| the playback| the audio)?$/.test(spoken)) {
            return { type: "pause" };
        }
        if (/^(resume|continue|unpause|resume song|continue playing|play again)$/.test(spoken)) {
            return { type: "resume" };
        }
        if (/^(next|next song|skip|skip song)$/.test(spoken)) {
            return { type: "next" };
        }
        if (/^(previous|previous song|prev|back)$/.test(spoken)) {
            return { type: "previous" };
        }
        return null;
    }

    function parseTrailingControl(spoken) {
        const words = spoken.split(" ");
        const maxTail = Math.min(5, words.length);
        for (let size = maxTail; size >= 1; size -= 1) {
            const tail = words.slice(-size).join(" ");
            const command = parseControlCommand(tail);
            if (command && command.type === "pause") {
                return command;
            }
        }
        return null;
    }

    function parseVoiceCommand(text, options = {}) {
        const raw = String(text || "").trim();
        const spoken = normalize(raw);
        if (!spoken) {
            return { type: "none" };
        }

        const wake = parseControlCommand(spoken);
        if (wake && wake.type === "wake") {
            return wake;
        }
        if (options.wakeOnly) {
            return { type: "ignore" };
        }

        const control = parseControlCommand(spoken) || parseTrailingControl(spoken);
        if (control) {
            return control;
        }

        const playMatch = spoken.match(/^play(?:\s+(.*))?$/);
        if (playMatch) {
            const rest = (playMatch[1] || "").trim();
            if (!rest || /^(song|the song|first|it|this)$/.test(rest)) {
                return { type: "play", index: 0 };
            }
            const numbered = rest.match(/^(?:song |result |number )?(\d+)$/);
            if (numbered) {
                return { type: "play", index: Math.max(0, parseInt(numbered[1], 10) - 1) };
            }
            return { type: "play", query: rest };
        }

        const searchMatch = spoken.match(/^(?:search(?: for)?|find|look up)\s+(.+)$/);
        if (searchMatch) {
            return { type: "search", query: searchMatch[1], explicit: true };
        }

        return { type: "search", query: raw, explicit: false };
    }

    window.parseVoiceCommand = parseVoiceCommand;
})();
