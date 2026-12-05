import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import type { AuthUser, Language, UserRole } from "../types";

interface LoginPageProps {
  onAuthSuccess: (token: string, user: AuthUser) => void;
}

const STUDENT_AVATARS = ["🎓", "👧🏽", "👦🏽", "👩🏽‍🎓", "🧑🏽‍🎓"];
const TEACHER_AVATARS = ["👩‍🏫", "👨‍🏫", "🧑‍🏫"];

export function LoginPage({ onAuthSuccess }: LoginPageProps) {
  const navigate = useNavigate();
  const [role, setRole] = useState<UserRole>("student");
  const [mode, setMode] = useState<"login" | "register">("login");

  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [language, setLanguage] = useState<Language>("en");
  const [avatar, setAvatar] = useState("🎓");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleRoleSwitch = (nextRole: UserRole) => {
    setRole(nextRole);
    setError("");
    setAvatar(nextRole === "teacher" ? "👩‍🏫" : "🎓");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !password) {
      setError("Please enter your email and password.");
      return;
    }

    if (mode === "register") {
      if (!displayName.trim()) {
        setError("Please enter your full name.");
        return;
      }
      if (password.length < 6) {
        setError("Password must be at least 6 characters.");
        return;
      }
    }

    setLoading(true);
    try {
      const res =
        mode === "register"
          ? await api.register({
              email: trimmedEmail,
              password,
              display_name: displayName.trim(),
              role,
              language,
              avatar,
            })
          : await api.login({
              email: trimmedEmail,
              password,
              role,
            });

      onAuthSuccess(res.token, res.user);
      navigate(res.user.role === "teacher" ? "/teacher" : "/student", {
        replace: true,
      });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  const avatars = role === "teacher" ? TEACHER_AVATARS : STUDENT_AVATARS;

  return (
    <div className="container" style={{ maxWidth: "490px", paddingTop: "28px" }}>
      <div className="card stack" style={{ gap: "18px" }}>
        <div className="row" style={{ gap: "14px", alignItems: "center" }}>
          <img
            src="/vidyasetu-logo.jpg"
            alt="VidyaSetu Logo"
            style={{
              width: "68px",
              height: "68px",
              objectFit: "cover",
              border: "3px solid var(--ink)",
              borderRadius: "6px",
              boxShadow: "3px 3px 0 var(--ink)",
              flexShrink: 0,
            }}
          />
          <div>
            <h1 style={{ margin: "0 0 4px", fontSize: "1.45rem" }}>
              {mode === "login" ? "Sign in to VidyaSetu" : "Create Account"}
            </h1>
            <p className="muted" style={{ margin: 0 }}>
              Choose Student or Teacher and continue with your email &amp; password.
            </p>
          </div>
        </div>

        {/* Role Selector */}
        <div className="grid-2" style={{ gridTemplateColumns: "1fr 1fr", gap: "10px" }}>
          <button
            type="button"
            onClick={() => handleRoleSwitch("student")}
            className={`btn ${role === "student" ? "btn-primary" : ""}`}
          >
            🎓 Student
          </button>
          <button
            type="button"
            onClick={() => handleRoleSwitch("teacher")}
            className={`btn ${role === "teacher" ? "btn-primary" : ""}`}
          >
            👩‍🏫 Teacher
          </button>
        </div>

        {/* Login / Create Account Tabs */}
        <div
          className="row"
          style={{
            background: "#f1f5f9",
            padding: "4px",
            borderRadius: "10px",
            gap: "4px",
          }}
        >
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError("");
            }}
            className={`btn btn-sm ${mode === "login" ? "btn-dark" : ""}`}
            style={{
              flex: 1,
              border: "none",
              background: mode === "login" ? undefined : "transparent",
            }}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setError("");
            }}
            className={`btn btn-sm ${mode === "register" ? "btn-dark" : ""}`}
            style={{
              flex: 1,
              border: "none",
              background: mode === "register" ? undefined : "transparent",
            }}
          >
            Create Account
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit} className="stack" style={{ gap: "14px" }}>
          {mode === "register" && (
            <div className="stack" style={{ gap: "6px" }}>
              <label htmlFor="vs-name" style={{ fontSize: "0.82rem", fontWeight: 600 }}>
                Full Name
              </label>
              <input
                id="vs-name"
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder={role === "teacher" ? "e.g., Meera Sharma" : "e.g., Aarav Patel"}
                className="input"
                required
              />
            </div>
          )}

          <div className="stack" style={{ gap: "6px" }}>
            <label htmlFor="vs-email" style={{ fontSize: "0.82rem", fontWeight: 600 }}>
              Email Address
            </label>
            <input
              id="vs-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={role === "teacher" ? "teacher@school.edu" : "student@school.edu"}
              className="input"
              required
            />
          </div>

          <div className="stack" style={{ gap: "6px" }}>
            <label htmlFor="vs-password" style={{ fontSize: "0.82rem", fontWeight: 600 }}>
              Password
            </label>
            <input
              id="vs-password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "register" ? "Minimum 6 characters" : "Enter your password"}
              className="input"
              minLength={mode === "register" ? 6 : 1}
              required
            />
          </div>

          {mode === "register" && (
            <>
              <div className="stack" style={{ gap: "6px" }}>
                <label htmlFor="vs-lang" style={{ fontSize: "0.82rem", fontWeight: 600 }}>
                  Preferred Language
                </label>
                <select
                  id="vs-lang"
                  value={language}
                  onChange={(e) => setLanguage(e.target.value as Language)}
                  className="select"
                >
                  <option value="en">English</option>
                  <option value="hi">हिंदी (Hindi)</option>
                  <option value="kn">ಕನ್ನಡ (Kannada)</option>
                </select>
              </div>

              <div className="stack" style={{ gap: "6px" }}>
                <span style={{ fontSize: "0.82rem", fontWeight: 600 }}>Avatar</span>
                <div className="row" style={{ gap: "8px" }}>
                  {avatars.map((av) => (
                    <button
                      key={av}
                      type="button"
                      onClick={() => setAvatar(av)}
                      className={`btn btn-sm ${avatar === av ? "btn-primary" : ""}`}
                      style={{ fontSize: "1.1rem", padding: "6px 10px" }}
                    >
                      {av}
                    </button>
                  ))}
                </div>
              </div>
            </>
          )}

          <button
            type="submit"
            disabled={loading}
            className="btn btn-primary btn-full"
          >
            {loading
              ? mode === "register"
                ? "Creating Account..."
                : "Signing In..."
              : mode === "register"
              ? `Create ${role === "teacher" ? "Teacher" : "Student"} Account`
              : `Sign In as ${role === "teacher" ? "Teacher" : "Student"}`}
          </button>
        </form>
      </div>
    </div>
  );
}
