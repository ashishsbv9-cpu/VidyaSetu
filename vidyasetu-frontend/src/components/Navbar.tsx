import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { api } from "../api";
import type { HealthStatus } from "../types";

export function Navbar() {
  const location = useLocation();
  const [health, setHealth] = useState<HealthStatus | null>(null);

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

  return (
    <header className="navbar">
      <div className="navbar-inner">
        <div className="brand-group">
          <span className="brand-title">VidyaSetu</span>
          <span className="pill">Low-Data Mode</span>
        </div>

        <nav className="nav-links">
          <Link
            to="/student"
            className={`nav-link ${
              location.pathname.startsWith("/student") ? "active" : ""
            }`}
          >
            Student View
          </Link>
          <Link
            to="/teacher"
            className={`nav-link ${
              location.pathname.startsWith("/teacher") ? "active" : ""
            }`}
          >
            Teacher View
          </Link>
        </nav>

        <button
          onClick={() => checkHealth(true)}
          title="Click to refresh router status"
          className={`status-btn ${isOnline ? "online" : "offline"}`}
        >
          <span className={`status-dot ${isOnline ? "online" : "offline"}`} />
          {health?.badge || "Checking..."}
        </button>
      </div>
    </header>
  );
}