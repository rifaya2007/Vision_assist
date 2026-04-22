/**
 * VisionAssist — Web Speech API Engine
 * Priority-queue TTS with per-object cooldowns.
 */

class SpeechEngine {
  constructor() {
    this.synth = window.speechSynthesis;
    this.voices = [];
    this.selectedVoice = null;
    this.rate = 0.9;
    this.volume = 1.0;
    this.enabled = true;
    this.queue = [];        // {text, priority}
    this.speaking = false;

    // Load voices (async in some browsers)
    this._loadVoices();
    if (speechSynthesis.onvoiceschanged !== undefined) {
      speechSynthesis.onvoiceschanged = () => this._loadVoices();
    }
  }

  _loadVoices() {
    this.voices = this.synth.getVoices();
    // Prefer a native English voice
    const preferred = this.voices.find(
      v => v.lang.startsWith('en') && v.localService
    ) || this.voices.find(v => v.lang.startsWith('en')) || this.voices[0];
    if (preferred && !this.selectedVoice) {
      this.selectedVoice = preferred;
    }
    // Populate voice select in UI
    const sel = document.getElementById('voiceSelect');
    if (sel && this.voices.length > 0) {
      sel.innerHTML = '';
      this.voices.forEach((v, i) => {
        const opt = document.createElement('option');
        opt.value = i;
        opt.textContent = `${v.name} (${v.lang})`;
        if (v === this.selectedVoice) opt.selected = true;
        sel.appendChild(opt);
      });
    }
  }

  setVoiceByIndex(index) {
    if (this.voices[index]) this.selectedVoice = this.voices[index];
  }

  setRate(r)   { this.rate = r; }
  setVolume(v) { this.volume = v; }
  toggle()     { this.enabled = !this.enabled; if (!this.enabled) this.synth.cancel(); return this.enabled; }

  /**
   * Speak a message. Priority 1 = most urgent (interrupts current).
   */
  speak(text, priority = 5) {
    if (!this.enabled || !text) return;

    // High-priority messages interrupt current speech
    if (priority <= 2) {
      this.synth.cancel();
      this.queue = this.queue.filter(q => q.priority <= priority);
    }

    // Avoid exact duplicate at top of queue
    if (this.queue.length > 0 && this.queue[0].text === text) return;

    this.queue.push({ text, priority });
    // Sort: lower priority number = spoken first
    this.queue.sort((a, b) => a.priority - b.priority);

    // Trim queue
    if (this.queue.length > 6) this.queue = this.queue.slice(0, 6);

    this._processQueue();
  }

  _processQueue() {
    if (this.speaking || this.queue.length === 0) return;
    const { text } = this.queue.shift();
    this.speaking = true;

    const utt = new SpeechSynthesisUtterance(text);
    utt.voice  = this.selectedVoice;
    utt.rate   = this.rate;
    utt.volume = this.volume;
    utt.pitch  = 1.0;

    utt.onend = utt.onerror = () => {
      this.speaking = false;
      this._processQueue();
    };

    this.synth.speak(utt);
  }

  cancel() { this.synth.cancel(); this.queue = []; this.speaking = false; }
}

// Export as global singleton
window.speechEngine = new SpeechEngine();
