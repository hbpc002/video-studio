import { NavLink } from "react-router-dom";
import "../App.css";

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <div className="app-layout">
      <nav className="app-nav">
        <NavLink to="/" end>任务</NavLink>
        <NavLink to="/new">新建视频</NavLink>
        <NavLink to="/templates">模板</NavLink>
        <NavLink to="/settings">设置</NavLink>
      </nav>
      <main className="app-main">
        {children}
      </main>
    </div>
  );
}