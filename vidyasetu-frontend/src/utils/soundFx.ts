const MUTE_STORAGE_KEY = "vidyasetu_sound_muted";

let audioCtx: AudioContext | null = null;
let masterGain: GainNode | null = null;
let noiseBuffer: AudioBuffer | null = null;

export function isSoundMuted(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(MUTE_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

export function setSoundMuted(muted: boolean): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(MUTE_STORAGE_KEY, muted ? "true" : "false");
  } catch {
    // ignore storage errors
  }
}

function getAudioContext(): AudioContext | null {
  if (typeof window === "undefined" || isSoundMuted()) return null;
  const Ctor =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext?: typeof AudioContext })
      .webkitAudioContext;
  if (!Ctor) return null;

  if (!audioCtx) {
    audioCtx = new Ctor();
    const compressor = audioCtx.createDynamicsCompressor();
    compressor.threshold.setValueAtTime(-3, audioCtx.currentTime);
    compressor.knee.setValueAtTime(10, audioCtx.currentTime);
    compressor.ratio.setValueAtTime(4, audioCtx.currentTime);
    masterGain = audioCtx.createGain();
    masterGain.gain.setValueAtTime(1.45, audioCtx.currentTime);
    masterGain.connect(compressor);
    compressor.connect(audioCtx.destination);
  }
  return audioCtx;
}

export function unlockSoundAudio(): void {
  const ctx = getAudioContext();
  if (!ctx) return;
  if (ctx.state === "suspended") {
    ctx.resume().catch(() => {});
  }
}

function getRunningContext(): { ctx: AudioContext; out: GainNode } | null {
  const ctx = getAudioContext();
  if (!ctx || !masterGain) return null;
  if (ctx.state === "suspended") {
    ctx.resume().catch(() => {});
    return null;
  }
  return { ctx, out: masterGain };
}

function withGestureAudio(
  fn: (ctx: AudioContext, out: GainNode) => void
): void {
  const ctx = getAudioContext();
  if (!ctx || !masterGain) return;
  const out = masterGain;
  if (ctx.state === "running") {
    fn(ctx, out);
  } else {
    ctx
      .resume()
      .then(() => {
        if (ctx.state === "running" && !isSoundMuted()) {
          fn(ctx, out);
        }
      })
      .catch(() => {});
  }
}

function getNoiseBuffer(ctx: AudioContext): AudioBuffer {
  if (noiseBuffer && noiseBuffer.sampleRate === ctx.sampleRate) {
    return noiseBuffer;
  }
  const len = Math.floor(ctx.sampleRate * 0.4);
  const buf = ctx.createBuffer(1, len, ctx.sampleRate);
  const data = buf.getChannelData(0);
  for (let i = 0; i < len; i++) {
    data[i] = Math.random() * 2 - 1;
  }
  noiseBuffer = buf;
  return buf;
}

function playTone(
  ctx: AudioContext,
  out: AudioNode,
  opts: {
    freq: number;
    endFreq?: number;
    type?: OscillatorType;
    startOffset?: number;
    duration: number;
    volume: number;
  }
): void {
  const t0 = ctx.currentTime + (opts.startOffset ?? 0);
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = opts.type || "sine";
  osc.frequency.setValueAtTime(opts.freq, t0);
  if (opts.endFreq && opts.endFreq > 0) {
    osc.frequency.exponentialRampToValueAtTime(
      opts.endFreq,
      t0 + opts.duration
    );
  }
  gain.gain.setValueAtTime(0.0001, t0);
  gain.gain.linearRampToValueAtTime(opts.volume, t0 + 0.012);
  gain.gain.exponentialRampToValueAtTime(0.0001, t0 + opts.duration);
  osc.connect(gain);
  gain.connect(out);
  osc.start(t0);
  osc.stop(t0 + opts.duration + 0.02);
}

/** Beat 1: Anime speed-streak whoosh during splash anticipation */
export function playSplashWhoosh(): void {
  const audio = getRunningContext();
  if (!audio) return;
  const { ctx, out } = audio;
  const now = ctx.currentTime;

  const src = ctx.createBufferSource();
  src.buffer = getNoiseBuffer(ctx);
  const filter = ctx.createBiquadFilter();
  filter.type = "bandpass";
  filter.Q.setValueAtTime(1.8, now);
  filter.frequency.setValueAtTime(520, now);
  filter.frequency.exponentialRampToValueAtTime(2600, now + 0.25);

  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0.001, now);
  gain.gain.linearRampToValueAtTime(0.55, now + 0.06);
  gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.28);

  src.connect(filter);
  filter.connect(gain);
  gain.connect(out);
  src.start(now);
  src.stop(now + 0.3);

  playTone(ctx, out, {
    freq: 280,
    endFreq: 980,
    type: "sine",
    duration: 0.24,
    volume: 0.24,
  });
}

/** Beat 2: Heavy Sakuga logo slam impact */
export function playSplashSlam(): void {
  const audio = getRunningContext();
  if (!audio) return;
  const { ctx, out } = audio;
  const now = ctx.currentTime;

  // Punchy mid-low thud audible even on laptop speakers
  playTone(ctx, out, {
    freq: 260,
    endFreq: 75,
    type: "triangle",
    duration: 0.3,
    volume: 0.62,
  });
  // Crisp harmonic sparkle on impact
  playTone(ctx, out, {
    freq: 523.25,
    endFreq: 1046.5,
    type: "sine",
    duration: 0.25,
    volume: 0.36,
  });

  // Short snare-like transient crack
  const src = ctx.createBufferSource();
  src.buffer = getNoiseBuffer(ctx);
  const hp = ctx.createBiquadFilter();
  hp.type = "highpass";
  hp.frequency.setValueAtTime(900, now);
  const g = ctx.createGain();
  g.gain.setValueAtTime(0.45, now);
  g.gain.exponentialRampToValueAtTime(0.0001, now + 0.12);
  src.connect(hp);
  hp.connect(g);
  g.connect(out);
  src.start(now);
  src.stop(now + 0.14);
}

/** Beat 3: Sequential ascending badge snap pops */
export function playSplashBadgePop(index: number): void {
  const audio = getRunningContext();
  if (!audio) return;
  const { ctx, out } = audio;
  const scale = [523.25, 659.25, 783.99, 1046.5];
  const base = scale[index % scale.length];
  playTone(ctx, out, {
    freq: base * 0.85,
    endFreq: base,
    type: "triangle",
    duration: 0.15,
    volume: 0.38,
  });
}

/** Beat 4 / Session Complete: Bright celebratory chime */
export function playSplashReadyFanfare(): void {
  withGestureAudio((ctx, out) => {
    const notes = [523.25, 659.25, 783.99, 1046.5];
    notes.forEach((freq, i) => {
      playTone(ctx, out, {
        freq,
        type: i === 3 ? "triangle" : "sine",
        startOffset: i * 0.065,
        duration: i === 3 ? 0.45 : 0.2,
        volume: i === 3 ? 0.48 : 0.36,
      });
    });
  });
}

/** Crisp tactile mechanical keyboard click while typing */
export function playKeyTick(key: string): void {
  withGestureAudio((ctx, out) => {
    const now = ctx.currentTime;
    const isActionKey =
      key === " " || key === "Enter" || key === "Backspace" || key === "Tab";
    const jitter = 0.92 + Math.random() * 0.16;

    // Wide tactile click transient (30-38ms)
    const src = ctx.createBufferSource();
    src.buffer = getNoiseBuffer(ctx);
    const bp = ctx.createBiquadFilter();
    bp.type = "bandpass";
    bp.frequency.setValueAtTime((isActionKey ? 1350 : 1950) * jitter, now);
    bp.Q.setValueAtTime(1.0, now);

    const g = ctx.createGain();
    g.gain.setValueAtTime(isActionKey ? 0.58 : 0.48, now);
    g.gain.exponentialRampToValueAtTime(0.0001, now + 0.036);
    src.connect(bp);
    bp.connect(g);
    g.connect(out);
    src.start(now);
    src.stop(now + 0.042);

    // Tactile keycap thock + crisp snap
    playTone(ctx, out, {
      freq: (isActionKey ? 380 : 720) * jitter,
      endFreq: (isActionKey ? 130 : 240) * jitter,
      type: "triangle",
      duration: isActionKey ? 0.065 : 0.045,
      volume: isActionKey ? 0.44 : 0.36,
    });
    playTone(ctx, out, {
      freq: (isActionKey ? 1200 : 2100) * jitter,
      endFreq: 900 * jitter,
      type: "sine",
      duration: 0.024,
      volume: 0.22,
    });
  });
}

/** Light tactile snap for UI buttons */
export function playUiClick(): void {
  withGestureAudio((ctx, out) => {
    playTone(ctx, out, {
      freq: 660,
      endFreq: 980,
      type: "triangle",
      duration: 0.055,
      volume: 0.26,
    });
  });
}

/** Rewarding uplifting chime for a correct quiz answer */
export function playCorrectSound(): void {
  withGestureAudio((ctx, out) => {
    const chord = [523.25, 659.25, 783.99, 1046.5];
    chord.forEach((freq, idx) => {
      playTone(ctx, out, {
        freq,
        type: idx % 2 === 0 ? "triangle" : "sine",
        startOffset: idx * 0.055,
        duration: idx === 3 ? 0.42 : 0.18,
        volume: idx === 3 ? 0.52 : 0.4,
      });
    });
  });
}

/** Clear, unmistakable descending buzzer-thud for an incorrect quiz answer */
export function playWrongSound(): void {
  withGestureAudio((ctx, out) => {
    const now = ctx.currentTime;

    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.setValueAtTime(1600, now);
    filter.connect(out);

    playTone(ctx, filter, {
      freq: 330,
      endFreq: 235,
      type: "sawtooth",
      startOffset: 0,
      duration: 0.16,
      volume: 0.4,
    });
    playTone(ctx, filter, {
      freq: 250,
      endFreq: 165,
      type: "sawtooth",
      startOffset: 0.13,
      duration: 0.25,
      volume: 0.46,
    });
  });
}
