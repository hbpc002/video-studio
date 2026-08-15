import React from "react";
import ReactDOM from "react-dom/client";
import { HashRouter, Routes, Route, NavLink } from "react-router-dom";
import TaskList from "./pages/TaskList";
import NewTask from "./pages/NewTask";
import TaskDetail from "./pages/TaskDetail";
import TemplatesPage from "./pages/TemplatesPage";
import SettingsPage from "./pages/SettingsPage";

const styles: Record<string, React.CSSProperties> = {
  nav: {
    display: "flex",
    gap: 4,
    background: "#fff",
    borderBottom: "1px solid #e5e7f0",
    padding: "0 16px",
  },
  link: {
    padding: "14px 16px",
    fontWeight: 600,
    color: "#6b7280",
    borderBottom: "2px solid transparent",
  },
  active: {
    color: "#4f46e5",
    borderBottom: "2px solid #4f46e5",
  },
};

function Layout() {
  return (
    <div style={{ minHeight: "100vh" }}>
      <nav style={styles.nav}>
        <NavLink to="/" end style={styles.link} className={({ isActive }) => (isActive ? "active-link" : "")}>
          任务
        </NavLink>
        <NavLink to="/new" style={styles.link} className={({ isActive }) => (isActive ? "active-link" : "")}>
          新建视频
        </NavLink>
        <NavLink to="/templates" style={styles.link} className={({ isActive }) => (isActive ? "active-link" : "")}>
          模板
        </NavLink>
        <NavLink to="/settings" style={styles.link} className={({ isActive }) => (isActive ? "active-link" : "")}>
          设置
        </NavLink>
      </nav>
      <style>{`.active-link{color:#4f46e5!important;border-bottom:2px solid #4f46e5!important}`}</style>
      <main style={{ padding: 24, maxWidth: 1100, margin: "0 auto" }}>
        <Routes>
          <Route path="/" element={<TaskList />} />
          <Route path="/new" element={<NewTask />} />
          <Route path="/tasks/:id" element={<TaskDetail />} />
          <Route path="/templates" element={<TemplatesPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Routes>
      </main>
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <HashRouter>
      <Layout />
    </HashRouter>
  </React.StrictMode>
);
