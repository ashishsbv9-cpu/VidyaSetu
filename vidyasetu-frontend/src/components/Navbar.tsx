import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import type { AuthUser, HealthStatus } from "../types";
import {
  isSoundMuted,
  playUiClick,
  setSoundMuted,
  unlockSoundAudio,
} from "../utils/soundFx";

interface NavbarProps {
  user: AuthUser | null;
  onLogout: () => void;
  onReplaySplash?: () => void;
}

export function Navbar({ user, onLogout, onReplaySplash }: NavbarProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [muted, setMuted] = useState<boolean>(() => isSoundMuted());

  const checkHealth = async (force = false) => {
    try {
      const data = await api.getHealth(force);
      setHealth(data);
    } catch {
      setHealth({
        online: false,
        badge: "Offline (Local AI)",
        cached: false,
        groq_model: "",
        ollama_model: "llama3.2:latest",
      });
    }
  };

  useEffect(() => {
    checkHealth(false);
    const id = setInterval(() => checkHealth(false), 20000);
    return () => clearInterval(id);
  }, []);

  const isOnline = health?.online ?? false;

  const handleLogoutClick = () => {
    onLogout();
    navigate("/login", { replace: true });
  };

  const handleToggleSound = () => {
    const next = !muted;
    setSoundMuted(next);
    setMuted(next);
    if (!next) {
      unlockSoundAudio();
      playUiClick();
    }
  };

  return (
    <header className="navbar">
      <div className="navbar-inner">
        <div className="brand-group">
          <button
            type="button"
            onClick={onReplaySplash}
            title="Click to replay animated logo intro"
            className="brand-logo-btn"
            data-sakuga
          >
            <img
              src="/vidyasetu-logo.jpg"
              alt="VidyaSetu"
              className="brand-logo-thumb"
            />
            <span className="brand-title">VIDYASETU</span>
          </button>
          <span className="pill">Low-Data Mode</span>
        </div>

        <nav className="nav-links">
          {!user ? (
            <Link
              to="/login"
              className={`nav-link ${
                location.pathname.startsWith("/login") ? "active" : ""
              }`}
            >
              Sign In
            </Link>
          ) : user.role === "student" ? (
            <Link
              to="/student"
              className={`nav-link ${
                location.pathname.startsWith("/student") ? "active" : ""
              }`}
            >
              Student View
            </Link>
          ) : (
            <Link
              to="/teacher"
              className={`nav-link ${
                location.pathname.startsWith("/teacher") ? "active" : ""
              }`}
            >
              Teacher View
            </Link>
          )}
        </nav>

        <div className="row" style={{ gap: "8px" }}>
          {user && (
            <>
              <span className="pill" title={user.email}>
                {user.avatar} {user.display_name} ({user.role})
              </span>
              <button
                type="button"
                onClick={handleLogoutClick}
                className="btn btn-sm"
              >
                Logout
              </button>
            </>
          )}

          <button
            type="button"
            onClick={handleToggleSound}
            title={muted ? "Unmute sound effects" : "Mute sound effects"}
            className="btn btn-sm"
            style={{ background: muted ? "#f1f5f9" : "#FEF9C3" }}
          >
            {muted ? "🔇 Muted" : "🔊 SFX"}
          </button>

          <button
            type="button"
            onClick={() => checkHealth(true)}
            title="Click to refresh router status"
            className={`status-btn ${isOnline ? "online" : "offline"}`}
          >
            <span className={`status-dot ${isOnline ? "online" : "offline"}`} />
            {health?.badge || "Checking..."}
          </button>
        </div>
      </div>
    </header>
  );
}
