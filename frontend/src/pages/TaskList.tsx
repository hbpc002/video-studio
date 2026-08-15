import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { Task } from "../types";

const STATUS_COLORS: Record<string, string> = {
  queued: "#f59e0b",
  running: "#3b82f6",
  awaiting_review: "#8b5cf6",
  completed: "#10b981",
  failed: "#ef4444",
  cancelled: "#9ca3af",
};

const STATUS_LABELS: Record<string, string> = {
  queued: "排队中",
  running: "生成中",
  awaiting_review: "待审核",
  completed: "已完成",
  failed: "失败",
  cancelled: "已取消",
};

export default function TaskList() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let stop = false;
    const load = async () => {
      try {
        const data = await api.listTasks();
        if (!stop) setTasks(data);
      } catch {
        // ignore
      }
      if (!stop) setLoading(false);
    };
    load();
    const iv = setInterval(load, 4000);
    return () => {
      stop = true;
      clearInterval(iv);
    };
  }, []);

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
        <h1 style={{ fontSize: 22 }}>视频任务</h1>
        <Link
          to="/new"
          style={{ background: "#4f46e5", color: "#fff", padding: "10px 20px", borderRadius: 8, fontWeight: 600 }}
        >
          + 新建视频
        </Link>
      </div>
      {loading ? (
        <p>加载中...</p>
      ) : tasks.length === 0 ? (
        <div style={{ background: "#fff", borderRadius: 12, padding: 60, textAlign: "center", color: "#9ca3af" }}>
          还没有任务，点击「新建视频」开始生成你的第一条视频
        </div>
      ) : (
        <div style={{ display: "grid", gap: 12 }}>
          {tasks.map((t) => (
            <Link
              key={t.id}
              to={`/tasks/${t.id}`}
              style={{ background: "#fff", borderRadius: 12, padding: 18, border: "1px solid #e5e7f0", display: "flex", alignItems: "center", justifyContent: "space-between" }}
            >
              <div>
                <div style={{ fontWeight: 700, fontSize: 16 }}>{t.topic}</div>
                <div style={{ color: "#6b7280", fontSize: 13, marginTop: 4 }}>
                  #{t.id} · {t.mode === "manual" ? "手动审核" : "全自动"} ·{" "}
                  {t.shots?.length ?? 0} 镜头 · {new Date(t.created_at).toLocaleString()}
                </div>
                {t.error && <div style={{ color: "#ef4444", fontSize: 13, marginTop: 4 }}>{t.error}</div>}
              </div>
              <div style={{ textAlign: "right" }}>
                <span style={{ background: STATUS_COLORS[t.status] || "#999", color: "#fff", padding: "4px 12px", borderRadius: 999, fontSize: 13, fontWeight: 600 }}>
                  {STATUS_LABELS[t.status] || t.status}
                </span>
                <div style={{ color: "#9ca3af", fontSize: 12, marginTop: 6 }}>
                  {t.current_step ? `当前: ${t.current_step}` : ""}
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
