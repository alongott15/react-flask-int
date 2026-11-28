/** Audio cues. iOS only allows audio after a user gesture, so call unlockAudio() from a tap. */

let ctx: AudioContext | null = null;
let voiceOn = true;

export function setVoice(on: boolean) {
  voiceOn = on;
}

export function unlockAudio(): void {
  try {
    const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!ctx && AC) ctx = new AC();
    void ctx?.resume();
    // Prime speech synthesis inside the gesture.
    if ("speechSynthesis" in window) {
      const u = new SpeechSynthesisUtterance(" ");
      u.volume = 0;
      window.speechSynthesis.speak(u);
    }
  } catch {
    /* audio unavailable */
  }
}

export function beep(freq = 880, ms = 140, volume = 0.25): void {
  if (!ctx) return;
  try {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.value = freq;
    const t = ctx.currentTime;
    gain.gain.setValueAtTime(0.0001, t);
    gain.gain.exponentialRampToValueAtTime(volume, t + 0.01);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + ms / 1000);
    osc.connect(gain).connect(ctx.destination);
    osc.start(t);
    osc.stop(t + ms / 1000 + 0.02);
  } catch {
    /* ignore */
  }
}

export function chirp(): void {
  beep(660, 90);
  setTimeout(() => beep(990, 120), 110);
}

export interface VoiceSpec {
  pitch: number;
  rate: number;
  prefer: string[];
}

let crewOn = true;

export function setCrew(on: boolean) {
  crewOn = on;
}

function pickVoice(prefer: string[]): SpeechSynthesisVoice | undefined {
  const voices = window.speechSynthesis.getVoices();
  if (!voices.length) return undefined;
  for (const hint of prefer) {
    const byName = voices.find((v) => v.name.toLowerCase().includes(hint.toLowerCase()));
    if (byName) return byName;
    if (/^[a-z]{2}-[A-Z]{2}$/.test(hint)) {
      const byLang = voices.find((v) => v.lang === hint);
      if (byLang) return byLang;
    }
  }
  return voices.find((v) => v.lang.startsWith("en"));
}

function utter(text: string, voice?: VoiceSpec): SpeechSynthesisUtterance {
  const u = new SpeechSynthesisUtterance(text);
  u.rate = voice?.rate ?? 1.02;
  u.pitch = voice?.pitch ?? 1.0;
  const v = voice ? pickVoice(voice.prefer) : undefined;
  if (v) u.voice = v;
  return u;
}

/** Important cue (intervals, pause/resume): interrupts anything being said. */
export function speak(text: string, voice?: VoiceSpec): void {
  if (!voiceOn || !("speechSynthesis" in window)) return;
  try {
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utter(text, voice));
  } catch {
    /* ignore */
  }
}

/** Queued line (stats, crew chatter): waits its turn, never interrupts. */
export function say(text: string, voice?: VoiceSpec, crew = false): void {
  if (!voiceOn || (crew && !crewOn) || !("speechSynthesis" in window)) return;
  try {
    if (crew && window.speechSynthesis.pending) return; // don't let chatter pile up
    window.speechSynthesis.speak(utter(text, voice));
  } catch {
    /* ignore */
  }
}

/** Play a transmission on demand (outside runs), ignoring the run-time voice toggles. */
export function playLine(text: string, voice?: VoiceSpec): void {
  if (!("speechSynthesis" in window)) return;
  try {
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utter(text, voice));
  } catch {
    /* ignore */
  }
}

export function stopSpeech(): void {
  try {
    window.speechSynthesis?.cancel();
  } catch {
    /* ignore */
  }
}

/** Play several lines in sequence (e.g. a transmission and the Dominion's reply). */
export function playLines(lines: { text: string; voice?: VoiceSpec }[]): void {
  if (!("speechSynthesis" in window)) return;
  try {
    window.speechSynthesis.cancel();
    for (const l of lines) window.speechSynthesis.speak(utter(l.text, l.voice));
  } catch {
    /* ignore */
  }
}
