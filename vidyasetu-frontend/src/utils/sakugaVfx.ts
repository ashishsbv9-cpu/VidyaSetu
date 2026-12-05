// Shared-canvas anime Sakuga VFX engine (zero external dependencies, 100% offline).

import {
  playCorrectSound,
  playKeyTick,
  playSplashReadyFanfare,
  playSplashSlam,
  playUiClick,
  playWrongSound,
  unlockSoundAudio,
} from "./soundFx";

interface WedgeParticle {
  kind: "wedge";
  x: number;
  y: number;
  vx: number;
  vy: number;
  angle: number;
  length: number;
  width: number;
  color: string;
  life: number;
  maxLife: number;
}

interface SmokeParticle {
  kind: "smoke";
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
  grow: number;
  fill: string;
  life: number;
  maxLife: number;
}

interface ShardParticle {
  kind: "shard";
  x: number;
  y: number;
  vx: number;
  vy: number;
  rot: number;
  vrot: number;
  size: number;
  color: string;
  life: number;
  maxLife: number;
}

interface SfxTextParticle {
  kind: "sfx";
  x: number;
  y: number;
  vy: number;
  text: string;
  rot: number;
  scale: number;
  color: string;
  life: number;
  maxLife: number;
}

interface RingParticle {
  kind: "ring";
  x: number;
  y: number;
  radius: number;
  maxRadius: number;
  color: string;
  life: number;
  maxLife: number;
}

type SakugaParticle =
  | WedgeParticle
  | SmokeParticle
  | ShardParticle
  | SfxTextParticle
  | RingParticle;

const SFX_WORDS = ["ドン!", "バシッ!", "ポン!", "カチッ!", "SNAP!"];
const INK = "#0b1120";
const PALETTE = ["#1d4ed8", "#3b82f6", "#facc15", "#ffffff", "#34d399"];

let overlayCanvas: HTMLCanvasElement | null = null;
let overlayCtx: CanvasRenderingContext2D | null = null;
let particles: SakugaParticle[] = [];
let rafId: number | null = null;
let installedDelegation = false;

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

function ensureCanvas(): CanvasRenderingContext2D | null {
  if (typeof document === "undefined" || prefersReducedMotion()) return null;
  if (!overlayCanvas || !document.body.contains(overlayCanvas)) {
    overlayCanvas = document.createElement("canvas");
    overlayCanvas.setAttribute("aria-hidden", "true");
    overlayCanvas.style.position = "fixed";
    overlayCanvas.style.inset = "0";
    overlayCanvas.style.width = "100vw";
    overlayCanvas.style.height = "100vh";
    overlayCanvas.style.pointerEvents = "none";
    overlayCanvas.style.zIndex = "9999";
    document.body.appendChild(overlayCanvas);
    overlayCtx = overlayCanvas.getContext("2d");
  }
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = Math.floor(window.innerWidth * dpr);
  const h = Math.floor(window.innerHeight * dpr);
  if (overlayCanvas.width !== w || overlayCanvas.height !== h) {
    overlayCanvas.width = w;
    overlayCanvas.height = h;
  }
  if (overlayCtx) {
    overlayCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  return overlayCtx;
}

function startLoop() {
  if (rafId !== null) return;
  const step = () => {
    const ctx = ensureCanvas();
    if (!ctx || !overlayCanvas) {
      rafId = null;
      return;
    }

    ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);

    const alive: SakugaParticle[] = [];
    for (const p of particles) {
      p.life += 1;
      if (p.life > p.maxLife) continue;
      const t = p.life / p.maxLife;
      const alpha = Math.max(0, 1 - t * t);

      ctx.save();
      ctx.globalAlpha = alpha;

      if (p.kind === "ring") {
        const r =
          p.radius + (p.maxRadius - p.radius) * (1 - Math.pow(1 - t, 3));
        ctx.beginPath();
        ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
        ctx.strokeStyle = INK;
        ctx.lineWidth = Math.max(1.5, (1 - t) * 7.5);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
        ctx.strokeStyle = p.color;
        ctx.lineWidth = Math.max(1, (1 - t) * 4);
        ctx.stroke();
      } else if (p.kind === "wedge") {
        p.x += p.vx;
        p.y += p.vy;
        p.vx *= 0.91;
        p.vy *= 0.91;
        const len = p.length * (1 - t * 0.55);
        const halfW = p.width * (1 - t * 0.65);

        ctx.translate(p.x, p.y);
        ctx.rotate(p.angle);
        ctx.beginPath();
        ctx.moveTo(len, 0);
        ctx.lineTo(-len * 0.35, -halfW);
        ctx.lineTo(-len * 0.15, 0);
        ctx.lineTo(-len * 0.35, halfW);
        ctx.closePath();
        ctx.fillStyle = p.color;
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = INK;
        ctx.stroke();
      } else if (p.kind === "smoke") {
        p.x += p.vx;
        p.y += p.vy;
        p.vx *= 0.92;
        p.vy *= 0.92;
        p.radius += p.grow * (1 - t * 0.4);

        ctx.beginPath();
        ctx.arc(p.x, p.y, Math.max(1, p.radius), 0, Math.PI * 2);
        ctx.fillStyle = p.fill;
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = INK;
        ctx.stroke();
      } else if (p.kind === "shard") {
        p.x += p.vx;
        p.y += p.vy;
        p.vy += 0.24;
        p.rot += p.vrot;
        const s = p.size * (1 - t * 0.45);

        ctx.translate(p.x, p.y);
        ctx.rotate(p.rot);
        ctx.fillStyle = p.color;
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2;
        ctx.fillRect(-s / 2, -s / 2, s, s);
        ctx.strokeRect(-s / 2, -s / 2, s, s);
      } else if (p.kind === "sfx") {
        p.y += p.vy;
        p.vy *= 0.9;
        const popScale =
          t < 0.2 ? 0.65 + (t / 0.2) * 0.55 : 1.2 - (t - 0.2) * 0.25;
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rot);
        ctx.scale(p.scale * popScale, p.scale * popScale);
        ctx.font = "900 18px system-ui, -apple-system, sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.lineWidth = 5;
        ctx.strokeStyle = INK;
        ctx.strokeText(p.text, 0, 0);
        ctx.fillStyle = p.color;
        ctx.fillText(p.text, 0, 0);
      }

      ctx.restore();
      alive.push(p);
    }

    particles = alive;
    if (particles.length > 0) {
      rafId = requestAnimationFrame(step);
    } else {
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
      rafId = null;
    }
  };
  rafId = requestAnimationFrame(step);
}

export function triggerImpactBurst(
  x: number,
  y: number,
  options?: {
    heavy?: boolean;
    accentColor?: string;
    secondaryColor?: string;
    sfx?: string;
  }
): void {
  if (!ensureCanvas()) return;
  const heavy = options?.heavy ?? false;
  const accent = options?.accentColor || PALETTE[0];
  const secondary = options?.secondaryColor || "#facc15";
  const wedgeCount = heavy ? 14 : 8;
  const smokeCount = heavy ? 8 : 4;

  particles.push({
    kind: "ring",
    x,
    y,
    radius: heavy ? 16 : 8,
    maxRadius: heavy ? 150 : 62,
    color: heavy ? secondary : accent,
    life: 0,
    maxLife: heavy ? 28 : 19,
  });

  for (let i = 0; i < wedgeCount; i++) {
    const angle = (Math.PI * 2 * i) / wedgeCount + (Math.random() - 0.5) * 0.35;
    const speed = (heavy ? 8.2 : 4.5) + Math.random() * (heavy ? 7.5 : 3.8);
    particles.push({
      kind: "wedge",
      x,
      y,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      angle,
      length: (heavy ? 26 : 14) + Math.random() * 10,
      width: heavy ? 7 : 4.5,
      color: i % 3 === 0 ? secondary : i % 2 === 0 ? "#ffffff" : accent,
      life: 0,
      maxLife: (heavy ? 24 : 16) + Math.floor(Math.random() * 6),
    });
  }

  for (let i = 0; i < smokeCount; i++) {
    const angle = Math.random() * Math.PI * 2;
    const speed = (heavy ? 3.5 : 1.9) + Math.random() * 2.6;
    particles.push({
      kind: "smoke",
      x: x + (Math.random() - 0.5) * 20,
      y: y + (Math.random() - 0.5) * 14,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - 0.6,
      radius: (heavy ? 11 : 5) + Math.random() * 5,
      grow: heavy ? 0.95 : 0.48,
      fill: i % 2 === 0 ? "#ffffff" : "#e2e8f0",
      life: 0,
      maxLife: (heavy ? 30 : 20) + Math.floor(Math.random() * 6),
    });
  }

  if (heavy) {
    for (let i = 0; i < 10; i++) {
      const angle = Math.random() * Math.PI * 2;
      const speed = 4.8 + Math.random() * 6.5;
      particles.push({
        kind: "shard",
        x,
        y,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - 2.4,
        rot: Math.random() * Math.PI,
        vrot: (Math.random() - 0.5) * 0.3,
        size: 7 + Math.random() * 7,
        color: i % 2 === 0 ? secondary : accent,
        life: 0,
        maxLife: 30,
      });
    }
  }

  const label =
    options?.sfx || SFX_WORDS[Math.floor(Math.random() * SFX_WORDS.length)];
  particles.push({
    kind: "sfx",
    x: x + (Math.random() - 0.5) * 26,
    y: y - (heavy ? 38 : 22),
    vy: -0.95,
    text: label,
    rot: (Math.random() - 0.5) * 0.25,
    scale: heavy ? 1.4 : 0.9,
    color: heavy ? secondary : "#ffffff",
    life: 0,
    maxLife: heavy ? 32 : 22,
  });

  startLoop();
}

export function triggerSplashImpact(x: number, y: number): void {
  playSplashSlam();
  triggerImpactBurst(x, y, {
    heavy: true,
    accentColor: "#1d4ed8",
    secondaryColor: "#facc15",
    sfx: "ドン!!",
  });
}

export function triggerVictoryShower(
  x: number,
  y: number,
  options?: { silentAudio?: boolean }
): void {
  if (!options?.silentAudio) {
    playSplashReadyFanfare();
  }
  if (!ensureCanvas()) return;
  triggerImpactBurst(x, y, {
    heavy: true,
    accentColor: "#10b981",
    secondaryColor: "#facc15",
    sfx: "NICE! ✨",
  });
  for (let i = 0; i < 14; i++) {
    const angle = -Math.PI * 0.85 + (Math.PI * 0.7 * i) / 13;
    const speed = 6 + Math.random() * 7;
    particles.push({
      kind: "shard",
      x: x + (Math.random() - 0.5) * 60,
      y,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - 3.0,
      rot: Math.random() * Math.PI,
      vrot: (Math.random() - 0.5) * 0.32,
      size: 8 + Math.random() * 6,
      color: i % 3 === 0 ? "#10b981" : i % 2 === 0 ? "#facc15" : "#2563eb",
      life: 0,
      maxLife: 38,
    });
  }
  startLoop();
}

export function triggerCorrectAnswerVfx(el: HTMLElement | null): void {
  playCorrectSound();
  if (!ensureCanvas()) return;
  if (!el) {
    triggerVictoryShower(window.innerWidth / 2, window.innerHeight * 0.45, {
      silentAudio: true,
    });
    return;
  }
  const rect = el.getBoundingClientRect();
  const cx = rect.left + rect.width / 2;
  const cy = rect.top + rect.height / 2;

  triggerImpactBurst(rect.left + 28, cy, {
    heavy: false,
    accentColor: "#10b981",
    secondaryColor: "#facc15",
    sfx: "✓",
  });
  triggerImpactBurst(rect.right - 28, cy, {
    heavy: false,
    accentColor: "#10b981",
    secondaryColor: "#facc15",
    sfx: "!",
  });
  triggerVictoryShower(cx, cy, { silentAudio: true });
}

export function triggerWrongAnswerVfx(el: HTMLElement | null): void {
  playWrongSound();
  if (!ensureCanvas()) return;
  const cx = el
    ? el.getBoundingClientRect().left + el.getBoundingClientRect().width / 2
    : window.innerWidth / 2;
  const cy = el
    ? el.getBoundingClientRect().top + el.getBoundingClientRect().height / 2
    : window.innerHeight * 0.45;
  triggerImpactBurst(cx, cy, {
    heavy: true,
    accentColor: "#e11d48",
    secondaryColor: "#fda4af",
    sfx: "ガーン!",
  });
}

export function triggerTrailPebble(x: number, y: number): void {
  if (!ensureCanvas()) return;
  for (let i = 0; i < 2; i++) {
    particles.push({
      kind: "smoke",
      x: x + (Math.random() - 0.5) * 6,
      y: y + (Math.random() - 0.5) * 6,
      vx: -1.4 - Math.random() * 1.4,
      vy: -0.7 - Math.random() * 1.1,
      radius: 3.5 + Math.random() * 3.5,
      grow: 0.28,
      fill: i === 0 ? "#facc15" : "#ffffff",
      life: 0,
      maxLife: 16,
    });
  }
  particles.push({
    kind: "shard",
    x,
    y,
    vx: -1.2 - Math.random() * 1.8,
    vy: -2.2 - Math.random() * 1.5,
    rot: Math.random() * Math.PI,
    vrot: (Math.random() - 0.5) * 0.3,
    size: 4.5 + Math.random() * 3,
    color: "#1d4ed8",
    life: 0,
    maxLife: 18,
  });
  startLoop();
}

export function triggerTypingSparks(
  el: HTMLInputElement | HTMLTextAreaElement,
  key: string
): void {
  if (!ensureCanvas()) return;
  const rect = el.getBoundingClientRect();
  const isTextarea = el.tagName === "TEXTAREA";
  const pos = el.selectionStart ?? el.value.length;
  const textBefore = el.value.slice(0, pos);
  const lastLine = isTextarea
    ? textBefore.split("\n").pop() || ""
    : textBefore;

  const estCharW = 8.4;
  const usableW = Math.max(40, rect.width - 28);
  const caretOffsetX = Math.min(usableW, 14 + lastLine.length * estCharW);
  const lineCount = isTextarea ? Math.min(3, textBefore.split("\n").length) : 1;
  const px = rect.left + caretOffsetX;
  const py = isTextarea
    ? rect.top + Math.min(rect.height - 12, 16 + (lineCount - 1) * 18)
    : rect.top + rect.height * 0.55;

  const isSpaceOrEnter = key === " " || key === "Enter";
  for (let i = 0; i < (isSpaceOrEnter ? 4 : 3); i++) {
    const angle = -Math.PI * 0.85 + Math.random() * Math.PI * 0.7;
    const speed = 1.8 + Math.random() * 2.4;
    particles.push({
      kind: "smoke",
      x: px + (Math.random() - 0.5) * 8,
      y: py,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - 0.4,
      radius: 3.2 + Math.random() * 3.2,
      grow: 0.25,
      fill: i === 0 ? "#facc15" : "#ffffff",
      life: 0,
      maxLife: 14,
    });
  }

  particles.push({
    kind: "wedge",
    x: px,
    y: py - 2,
    vx: (Math.random() - 0.5) * 3.2,
    vy: -2.4 - Math.random() * 1.4,
    angle: -Math.PI / 2 + (Math.random() - 0.5) * 0.9,
    length: isSpaceOrEnter ? 13 : 9,
    width: 3.2,
    color: isSpaceOrEnter ? "#1d4ed8" : "#facc15",
    life: 0,
    maxLife: 13,
  });

  if (isSpaceOrEnter) {
    particles.push({
      kind: "sfx",
      x: px + 4,
      y: py - 16,
      vy: -0.7,
      text: "カチ",
      rot: (Math.random() - 0.5) * 0.25,
      scale: 0.65,
      color: "#facc15",
      life: 0,
      maxLife: 15,
    });
  }

  startLoop();
}

export function installSakugaDelegation(): () => void {
  if (typeof document === "undefined" || installedDelegation) {
    return () => {};
  }
  installedDelegation = true;

  const handleUnlock = () => {
    unlockSoundAudio();
  };

  const handleClick = (e: MouseEvent) => {
    unlockSoundAudio();
    const target = e.target as HTMLElement | null;
    if (!target) return;
    const btn = target.closest(
      ".btn, .option-btn, .status-btn, .nav-link, [data-sakuga]"
    ) as HTMLElement | null;
    if (!btn || (btn as HTMLButtonElement).disabled) return;

    const rect = btn.getBoundingClientRect();
    const cx = e.clientX > 0 ? e.clientX : rect.left + rect.width / 2;
    const cy = e.clientY > 0 ? e.clientY : rect.top + rect.height / 2;
    const isPrimary =
      btn.classList.contains("btn-primary") ||
      btn.classList.contains("btn-success") ||
      btn.classList.contains("btn-dark");

    btn.classList.remove("sakuga-snap-hit");
    void btn.offsetWidth;
    btn.classList.add("sakuga-snap-hit");

    if (!btn.classList.contains("option-btn")) {
      playUiClick();
    }

    triggerImpactBurst(cx, cy, {
      heavy: false,
      accentColor: isPrimary ? "#facc15" : "#1d4ed8",
    });
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    unlockSoundAudio();
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const isTypingKey =
      e.key.length === 1 ||
      e.key === "Backspace" ||
      e.key === "Delete" ||
      e.key === "Enter" ||
      e.key === "Tab";
    if (!isTypingKey) return;

    const target = e.target as HTMLElement | null;
    if (!target) return;

    const isEditableField =
      target.matches(
        'input:not([type="file"]):not([type="checkbox"]):not([type="radio"]):not([type="range"]):not([type="button"]):not([type="submit"]), textarea, [contenteditable="true"]'
      ) || target.isContentEditable;

    if (!isEditableField) return;

    playKeyTick(e.key);

    if (
      target instanceof HTMLInputElement ||
      target instanceof HTMLTextAreaElement
    ) {
      target.classList.remove("sakuga-type-bump");
      void target.offsetWidth;
      target.classList.add("sakuga-type-bump");
      triggerTypingSparks(target, e.key);
    }
  };

  document.addEventListener("pointerdown", handleUnlock, true);
  document.addEventListener("click", handleClick, true);
  document.addEventListener("keydown", handleKeyDown, true);

  return () => {
    installedDelegation = false;
    document.removeEventListener("pointerdown", handleUnlock, true);
    document.removeEventListener("click", handleClick, true);
    document.removeEventListener("keydown", handleKeyDown, true);
  };
}
