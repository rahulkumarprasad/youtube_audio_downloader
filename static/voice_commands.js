(function () {
    function normalize(text) {
        return String(text || "")
            .toLowerCase()
            .replace(/[^\p{L}\p{M}\p{N}\s]/gu, " ")
            .replace(/\s+/g, " ")
            .trim();
    }

    function parseControlCommand(spoken) {
        if (/^(?:(?:please |kindly )?(?:voice|boys|vice)\s*control\s+(?:on|own)|(?:start|turn on|enable)\s+(?:the\s+)?(?:voice(?:\s+control)?|voice control|commands)|commands?\s+on|start voice|turn on voice|hey youtube|आवाज चालू|वॉइस कंट्रोल ऑन)$/.test(spoken)) {
            return { type: "wake" };
        }
        if (/^(?:(?:please |kindly )?(?:voice|boys|vice)\s*control\s+(?:off|of|or|ov|awf)|(?:stop|turn off|disable)\s+(?:the\s+)?(?:voice(?:\s+control)?|listening|commands)|commands?\s+(?:off|of)|stop listening|turn off voice|आवाज बंद)$/.test(spoken)) {
            return { type: "sleep" };
        }
        if (/^(please |kindly |can you |could you )?(stop|pause|interrupt|halt|ruko|roko|band karo|rok do)( it| this| that| now| song| music| playing| playback| the song| the music| the playback| the audio)?$/.test(spoken)) {
            return { type: "pause" };
        }
        if (/^(रुको|रोको|बंद|बंद करो|रोक दो|गाना रोको|गाना बंद करो)$/.test(spoken)) {
            return { type: "pause" };
        }
        if (/^(resume|continue|unpause|resume song|continue playing|play again|chalao|chalu karo|फिर चलाओ|चालू करो)$/.test(spoken)) {
            return { type: "resume" };
        }
        if (/^(next|next song|skip|skip song|agla|अगला|अगला गाना)$/.test(spoken)) {
            return { type: "next" };
        }
        if (/^(previous|previous song|prev|back|pichla|पिछला|पिछला गाना)$/.test(spoken)) {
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
            if (command && (command.type === "pause" || command.type === "sleep" || command.type === "wake")) {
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

        const control = parseControlCommand(spoken) || (options.playing ? null : parseTrailingControl(spoken));
        if (control) {
            return control;
        }
        if (options.playing) {
            const playMatchWhilePlaying = spoken.match(/^(?:play|chalao|बजाओ|चलाओ)(?:\s+(.*))?$/);
            if (playMatchWhilePlaying) {
                const rest = (playMatchWhilePlaying[1] || "").trim();
                if (!rest || /^(song|the song|it|this)$/.test(rest)) {
                    return { type: "play" };
                }
            }
            const searchMatchWhilePlaying = spoken.match(/^(?:search(?: for)?|find|look up|dhundo|खोजो|सर्च)\s+(.+)$/);
            if (searchMatchWhilePlaying) {
                return { type: "search", query: searchMatchWhilePlaying[1], explicit: true };
            }
            return { type: "ignore" };
        }

        const playMatch = spoken.match(/^(?:play|chalao|बजाओ|चलाओ)(?:\s+(.*))?$/);
        if (playMatch) {
            const rest = (playMatch[1] || "").trim();
            if (!rest || /^(song|the song|it|this)$/.test(rest)) {
                return { type: "play" };
            }
            if (/^(first|first song|song 1|result 1|number 1)$/.test(rest)) {
                return { type: "play", index: 0 };
            }
            const numbered = rest.match(/^(?:song |result |number )?(\d+)$/);
            if (numbered) {
                return { type: "play", index: Math.max(0, parseInt(numbered[1], 10) - 1) };
            }
            return { type: "play", query: rest };
        }

        const searchMatch = spoken.match(/^(?:search(?: for)?|find|look up|dhundo|खोजो|सर्च)\s+(.+)$/);
        if (searchMatch) {
            return { type: "search", query: searchMatch[1], explicit: true };
        }

        return { type: "search", query: raw, explicit: false };
    }

    window.parseVoiceCommand = parseVoiceCommand;
})();
