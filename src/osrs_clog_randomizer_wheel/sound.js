// The sounds, made by the browser as they play, so there are no audio files.
// spinner.py puts this file in front of spinner.js.

const VOLUME = 0.6;

// The fanfare for a new goal: [seconds from the start, MIDI note, seconds long].
const FANFARE = [
  [0, 67, 0.22],
  [0.12, 72, 0.22],
  [0.24, 76, 0.22],
  [0.36, 79, 0.4],
  [0.6, 77, 0.2],
  [0.72, 79, 0.2],
  [0.84, 84, 1.2],
];
const LAST_CHORD = [48, 60, 64, 67];

const SOUNDS = {
  start(out, at) {
    noise(out, at, { from: 250, to: 1900, peak: 1.8, seconds: 0.4, attack: 0.15 });
  },
  tick(out, at) {
    tone(out, at, { shape: "triangle", from: 1500, to: 700, peak: 0.3, seconds: 0.04 });
    noise(out, at, { from: 2600, peak: 0.25, seconds: 0.02 });
  },
  land(out, at) {
    for (const [wait, key, seconds] of FANFARE) {
      const from = pitch(key);
      tone(out, at + wait, { shape: "triangle", from, peak: 0.32, seconds });
      tone(out, at + wait, { shape: "square", from, peak: 0.05, seconds });
    }
    const [lastNote, , seconds] = FANFARE.at(-1);
    for (const key of LAST_CHORD) {
      tone(out, at + lastNote, { shape: "triangle", from: pitch(key), peak: 0.12, seconds });
    }
  },
  remove(out, at) {
    tone(out, at, { shape: "sine", from: 190, to: 55, peak: 0.8, seconds: 0.22 });
    noise(out, at, { from: 500, to: 150, peak: 0.4, seconds: 0.1 });
  },
};

let audio = null;

// Browsers only allow sound after a click, so call this from a click handler.
function wakeAudio() {
  if (!window.AudioContext) return;
  audio ??= new AudioContext();
  if (audio.state !== "running") audio.resume();
}

function play(name) {
  if (audio?.state !== "running") return;
  const out = audio.createGain();
  out.gain.value = VOLUME;
  out.connect(audio.destination);
  SOUNDS[name](out, audio.currentTime);
}

function pitch(key) {
  return 440 * 2 ** ((key - 69) / 12);
}

function tone(out, at, { shape, from, to = from, ...volume }) {
  const source = out.context.createOscillator();
  source.type = shape;
  source.frequency.setValueAtTime(from, at);
  source.frequency.exponentialRampToValueAtTime(to, at + volume.seconds);
  source.connect(fade(out, at, volume));
  source.start(at);
  source.stop(at + volume.seconds);
}

// A hiss around one pitch, which can slide to another.
function noise(out, at, { from, to = from, ...volume }) {
  const { context } = out;
  const length = Math.ceil(context.sampleRate * volume.seconds);
  const buffer = context.createBuffer(1, length, context.sampleRate);
  const samples = buffer.getChannelData(0);
  for (let i = 0; i < length; i += 1) samples[i] = Math.random() * 2 - 1;
  const source = context.createBufferSource();
  source.buffer = buffer;
  const filter = context.createBiquadFilter();
  filter.type = "bandpass";
  filter.frequency.setValueAtTime(from, at);
  filter.frequency.exponentialRampToValueAtTime(to, at + volume.seconds);
  source.connect(filter).connect(fade(out, at, volume));
  source.start(at);
}

// Rise quickly to the peak, then die away. Without this, every sound would click.
function fade(out, at, { peak, seconds, attack = 0.004 }) {
  const node = out.context.createGain();
  node.gain.setValueAtTime(0.0001, at);
  node.gain.exponentialRampToValueAtTime(peak, at + attack);
  node.gain.exponentialRampToValueAtTime(0.0001, at + seconds);
  node.connect(out);
  return node;
}
