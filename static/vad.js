class VoiceActivityDetector {
    constructor(options = {}) {
        this.startThreshold = options.startThreshold ?? 0.025;
        this.endThreshold = options.endThreshold ?? 0.014;
        this.startFrames = options.startFrames ?? 3;
        this.hangoverFrames = options.hangoverFrames ?? 14;
        this.minSpeechFrames = options.minSpeechFrames ?? 5;
        this.noiseFloor = options.noiseFloor ?? 0.008;
        this.reset();
    }

    reset() {
        this.speaking = false;
        this.loudFrames = 0;
        this.silentFrames = 0;
        this.speechFrames = 0;
    }

    process(rms) {
        const level = Number.isFinite(rms) ? Math.max(0, rms) : 0;
        if (!this.speaking && level < this.startThreshold) {
            this.noiseFloor = (this.noiseFloor * 0.95) + (level * 0.05);
        }

        const startLevel = Math.max(this.startThreshold, this.noiseFloor * 3.2);
        const endLevel = Math.max(this.endThreshold, this.noiseFloor * 1.8);
        let event = null;
        let valid = false;

        if (!this.speaking) {
            if (level >= startLevel) {
                this.loudFrames += 1;
                if (this.loudFrames >= this.startFrames) {
                    this.speaking = true;
                    this.speechFrames = this.loudFrames;
                    this.silentFrames = 0;
                    event = "speechstart";
                }
            } else {
                this.loudFrames = 0;
            }
        } else {
            this.speechFrames += 1;
            if (level <= endLevel) {
                this.silentFrames += 1;
                if (this.silentFrames >= this.hangoverFrames) {
                    valid = this.speechFrames - this.silentFrames >= this.minSpeechFrames;
                    this.reset();
                    event = "speechend";
                }
            } else {
                this.silentFrames = 0;
            }
        }

        return {
            speaking: this.speaking,
            event,
            valid,
            level,
            startLevel,
            endLevel,
        };
    }
}

window.VoiceActivityDetector = VoiceActivityDetector;
