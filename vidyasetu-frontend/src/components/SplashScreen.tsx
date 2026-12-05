import { useEffect, useRef, useState } from "react";
import {
  triggerImpactBurst,
  triggerSplashImpact,
  triggerTrailPebble,
  triggerVictoryShower,
} from "../utils/sakugaVfx";
import {
  playSplashBadgePop,
  playSplashWhoosh,
  unlockSoundAudio,
} from "../utils/soundFx";

interface SplashScreenProps {
  onComplete: () => void;
}

type SplashStage = "intro" | "slam" | "showcase" | "ready" | "exit";

const STATUS_MESSAGES = [
  "IGNITING SAKUGA ENGINE...",
  "BRIDGING CLASSROOMS & NOTES...",
  "CALIBRATING MULTILINGUAL AI TUTOR...",
  "ALL SYSTEMS READY! ✓",
];

export function SplashScreen({ onComplete }: SplashScreenProps) {
  const [stage, setStage] = useState<SplashStage>("intro");
  const [unlockedBadges, setUnlockedBadges] = useState<number>(0);
  const [statusIndex, setStatusIndex] = useState<number>(0);
  const progressRef = useRef<HTMLDivElement | null>(null);
  const exitedRef = useRef(false);

  useEffect(() => {
    const timers: number[] = [];

    // Beat 1 (0.3s - 0.85s): Anticipation speed-streaks converging to center
    timers.push(
      window.setTimeout(() => {
        playSplashWhoosh();
        triggerImpactBurst(window.innerWidth * 0.25, window.innerHeight * 0.35, {
          accentColor: "#1d4ed8",
          sfx: "シュッ",
        });
        triggerImpactBurst(window.innerWidth * 0.75, window.innerHeight * 0.35, {
          accentColor: "#facc15",
          sfx: "シュッ",
        });
      }, 320)
    );

    // Beat 2 (0.95s): Logo Slams In with Impact Flash + Camera Shake + Heavy Burst
    timers.push(
      window.setTimeout(() => {
        setStage("slam");
        triggerSplashImpact(window.innerWidth / 2, window.innerHeight * 0.42);
      }, 950)
    );

    // Beat 3 (1.45s - 4.3s): Feature Showcase Wave with Sequential Badge Pop Bursts
    timers.push(
      window.setTimeout(() => {
        setStage("showcase");
        setStatusIndex(1);
      }, 1450)
    );

    const badgeTimings = [1700, 2350, 3000, 3650];
    const badgeSfx = ["バシッ!", "ポン!", "カチッ!", "ドン!"];
    badgeTimings.forEach((ms, idx) => {
      timers.push(
        window.setTimeout(() => {
          setUnlockedBadges(idx + 1);
          playSplashBadgePop(idx);
          const xRatio = 0.26 + idx * 0.16;
          triggerImpactBurst(
            window.innerWidth * xRatio,
            window.innerHeight * 0.67,
            {
              accentColor: idx % 2 === 0 ? "#1d4ed8" : "#10b981",
              secondaryColor: "#facc15",
              sfx: badgeSfx[idx],
            }
          );
          if (idx === 2) setStatusIndex(2);
        }, ms)
      );
    });

    // Beat 4 (5.6s): Charge Bar Reaches 100% -> Ready Celebration Shower!
    timers.push(
      window.setTimeout(() => {
        setStage("ready");
        setStatusIndex(3);
        triggerVictoryShower(window.innerWidth / 2, window.innerHeight * 0.45);
      }, 5600)
    );

    // Beat 5 (6.35s -> 6.75s): Curtain Wipe Exit (~6.75s total)
    timers.push(
      window.setTimeout(() => {
        setStage("exit");
      }, 6350)
    );

    timers.push(
      window.setTimeout(() => {
        if (!exitedRef.current) {
          exitedRef.current = true;
          onComplete();
        }
      }, 6750)
    );

    // Emit Sakuga ground pebbles & sparks off the advancing progress bar head
    const trailTimer = window.setInterval(() => {
      const fillEl = progressRef.current;
      if (!fillEl) return;
      const r = fillEl.getBoundingClientRect();
      if (r.width > 12 && r.width < 325) {
        triggerTrailPebble(r.right, r.top + r.height * 0.5);
      }
    }, 240);

    return () => {
      timers.forEach((id) => window.clearTimeout(id));
      window.clearInterval(trailTimer);
    };
  }, [onComplete]);

  const handleSkip = () => {
    if (exitedRef.current) return;
    exitedRef.current = true;
    setStage("exit");
    window.setTimeout(onComplete, 260);
  };

  return (
    <div
      className={`sakuga-splash ${stage === "slam" ? "sakuga-shake" : ""} ${
        stage === "exit" ? "is-exiting" : ""
      }`}
      onPointerDown={() => unlockSoundAudio()}
      role="dialog"
      aria-label="VidyaSetu animated splash screen"
    >
      {/* Anime radial speed-lines backdrop */}
      <svg
        className="sakuga-speed-bg"
        viewBox="0 0 800 800"
        preserveAspectRatio="xMidYMid slice"
        aria-hidden="true"
      >
        <g stroke="#0b1120" strokeOpacity="0.09" strokeWidth="3">
          {Array.from({ length: 28 }).map((_, i) => {
            const angle = (i * (360 / 28) * Math.PI) / 180;
            const x1 = 400 + Math.cos(angle) * 125;
            const y1 = 400 + Math.sin(angle) * 125;
            const x2 = 400 + Math.cos(angle) * 580;
            const y2 = 400 + Math.sin(angle) * 580;
            return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} />;
          })}
        </g>
        <g stroke="#1d4ed8" strokeOpacity="0.2" strokeWidth="4.5">
          {Array.from({ length: 14 }).map((_, i) => {
            const angle = ((i * (360 / 14) + 12) * Math.PI) / 180;
            const x1 = 400 + Math.cos(angle) * 175;
            const y1 = 400 + Math.sin(angle) * 175;
            const x2 = 400 + Math.cos(angle) * 580;
            const y2 = 400 + Math.sin(angle) * 580;
            return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} />;
          })}
        </g>
      </svg>

      {/* Neo-Brutalist framing corners */}
      <div className="sakuga-corner tl" aria-hidden="true" />
      <div className="sakuga-corner tr" aria-hidden="true" />
      <div className="sakuga-corner bl" aria-hidden="true" />
      <div className="sakuga-corner br" aria-hidden="true" />

      {/* Single-frame impact invert flash */}
      {stage === "slam" && <div className="sakuga-impact-flash" />}

      <button
        type="button"
        onClick={handleSkip}
        className="btn btn-sm sakuga-skip-btn"
      >
        Skip →
      </button>

      <div className="sakuga-splash-center">
        <div className="sakuga-logo-stage">
          {stage !== "intro" && <div className="sakuga-aura-ring" aria-hidden="true" />}
          <div
            className={`sakuga-logo-frame ${
              stage !== "intro" ? "slammed" : ""
            } ${stage === "ready" ? "logo-ready-pulse" : ""}`}
          >
            <img
              src="/vidyasetu-logo.jpg"
              alt="VidyaSetu Logo"
              className="sakuga-logo-img"
            />
          </div>
          {stage === "ready" && (
            <div className="sakuga-ready-stamp">READY! ✓</div>
          )}
        </div>

        <div className="sakuga-status-banner">{STATUS_MESSAGES[statusIndex]}</div>

        <div className="sakuga-splash-pills visible">
          {unlockedBadges >= 1 && (
            <span className="brutal-tag tag-yellow sakuga-tag-pop">
              OFFLINE-FIRST
            </span>
          )}
          {unlockedBadges >= 2 && (
            <span className="brutal-tag tag-blue sakuga-tag-pop">
              EN • हिंदी • ಕನ್ನಡ
            </span>
          )}
          {unlockedBadges >= 3 && (
            <span className="brutal-tag tag-mint sakuga-tag-pop">
              PRIVATE CLASSROOMS
            </span>
          )}
          {unlockedBadges >= 4 && (
            <span className="brutal-tag tag-yellow sakuga-tag-pop">
              VOICE + SVG TUTOR
            </span>
          )}
        </div>

        <div className="sakuga-progress-track sakuga-progress-long" aria-hidden="true">
          <div
            ref={progressRef}
            className="sakuga-progress-fill sakuga-progress-fill-long"
          />
        </div>
      </div>
    </div>
  );
}
