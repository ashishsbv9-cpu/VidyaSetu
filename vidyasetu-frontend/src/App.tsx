import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import {
  api,
  clearStoredAuth,
  getStoredToken,
  getStoredUser,
  setStoredAuth,
} from "./api";
import { Navbar } from "./components/Navbar";
import { SplashScreen } from "./components/SplashScreen";
import { LoginPage } from "./pages/LoginPage";
import { StudentPage } from "./pages/StudentPage";
import { TeacherPage } from "./pages/TeacherPage";
import type { AuthUser } from "./types";
import { installSakugaDelegation } from "./utils/sakugaVfx";

export function App() {
  const [user, setUser] = useState<AuthUser | null>(() => getStoredUser());
  const [showSplash, setShowSplash] = useState(true);

  useEffect(() => {
    const cleanupSakuga = installSakugaDelegation();
    const token = getStoredToken();
    if (token) {
      api
        .getMe()
        .then((res) => {
          setUser(res.user);
          setStoredAuth(token, res.user);
        })
        .catch(() => {
          clearStoredAuth();
          setUser(null);
        });
    }
    return cleanupSakuga;
  }, []);

  const handleSplashDone = useCallback(() => {
    setShowSplash(false);
  }, []);

  const handleAuthSuccess = (token: string, authedUser: AuthUser) => {
    setStoredAuth(token, authedUser);
    setUser(authedUser);
  };

  const handleLogout = () => {
    clearStoredAuth();
    setUser(null);
  };

  const homePath = !user
    ? "/login"
    : user.role === "teacher"
    ? "/teacher"
    : "/student";

  return (
    <BrowserRouter>
      {showSplash && <SplashScreen onComplete={handleSplashDone} />}
      <Navbar
        user={user}
        onLogout={handleLogout}
        onReplaySplash={() => setShowSplash(true)}
      />
      <main>
        <Routes>
          <Route path="/" element={<Navigate to={homePath} replace />} />
          <Route
            path="/login"
            element={
              user ? (
                <Navigate to={homePath} replace />
              ) : (
                <LoginPage onAuthSuccess={handleAuthSuccess} />
              )
            }
          />
          <Route
            path="/student"
            element={
              !user ? (
                <Navigate to="/login" replace />
              ) : user.role !== "student" ? (
                <Navigate to="/teacher" replace />
              ) : (
                <StudentPage user={user} />
              )
            }
          />
          <Route
            path="/teacher"
            element={
              !user ? (
                <Navigate to="/login" replace />
              ) : user.role !== "teacher" ? (
                <Navigate to="/student" replace />
              ) : (
                <TeacherPage user={user} />
              )
            }
          />
          <Route path="*" element={<Navigate to={homePath} replace />} />
        </Routes>
      </main>
    </BrowserRouter>
  );
}

export default App;
