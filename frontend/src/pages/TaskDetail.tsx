import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, assetUrl } from "../api/client";
import type { Task } from "../types";

const STATUS_LABELS: Record<string, string> = {
  queued: "排队中",
  running: "生成中",
  awaiting_review: "待审核",
  completed: "已完成",
  failed: "失败",
  cancelled: "已取消",
};

const STEPS: Record<string, string> = {
  draft: "剧本",
  images: "配图",
  tts: "配音",
  composite: "合成",
  done: "完成",
};

export default function TaskDetail() {
  const { id } = useParams();
  const taskId = Number(id);
  const [task, setTask] = useState<Task | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setTask(await api.getTask(taskId));
    } catch {
      // ignore polling errors
    }
  }, [taskId]);

  useEffect(() => {
    load();
    const iv = setInterval(load, 3000);
    return () => clearInterval(iv);
  }, [load]);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await fn();
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  if (!task) return <p>加载中...</p>;

  const running = task.status === "queued" || task.status === "running";
  const reviewable = task.status === "awaiting_review";

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
        <div>
          <h1 style={{ fontSize: 22 }}>{task.topic}</h1>
          <div style={{ color: "#6b7280", fontSize: 13, marginTop: 4 }}>
            #{task.id} · {task.mode === "manual" ? "手动审核" : "全自动"} · {new Date(task.created_at).toLocaleString()}
          </div>
        </div>
        <div style={{ textAlign: "right" }}>
          <span style={{ background: task.status === "completed" ? "#10b981" : reviewable ? "#8b5cf6" : "#3b82f6", color: "#fff", padding: "4px 12px", borderRadius: 999, fontSize: 13, fontWeight: 600 }}>
            {STATUS_LABELS[task.status] || task.status}
          </span>
          {task.current_step && (
            <div style={{ color: "#6b7280", fontSize: 13, marginTop: 6 }}>阶段: {STEPS[task.current_step] || task.current_step}</div>
          )}
        </div>
      </div>

      {task.error && (
        <div style={{ background: "#fef2f2", border: "1px solid #fecaca", color: "#b91c1c", borderRadius: 8, padding: 12, marginBottom: 16 }}>
          {task.error}
        </div>
      )}

      {task.status === "completed" && task.video_path && (
        <div style={{ background: "#fff", borderRadius: 12, padding: 16, border: "1px solid #e5e7f0", marginBottom: 16 }}>
          <h3 style={{ marginBottom: 10 }}>成片预览</h3>
          <video controls style={{ width: "100%", maxWidth: 720, borderRadius: 8 }} src={assetUrl(task.run_dir, task.video_path)} />
          <a href={assetUrl(task.run_dir, task.video_path)} download style={{ display: "inline-block", marginTop: 12, color: "#4f46e5", fontWeight: 600 }}>
            下载视频
          </a>
        </div>
      )}

      {reviewable && (
        <div style={{ background: "#eef2ff", border: "1px solid #c7d2fe", borderRadius: 12, padding: 16, marginBottom: 16 }}>
          <h3 style={{ marginBottom: 8, color: "#4338ca" }}>待你审核</h3>
          <div style={{ display: "flex", gap: 8 }}>
            <button
              onClick={() => act(() => api.approve(taskId))}
              disabled={busy}
              style={{ background: "#10b981", color: "#fff", border: "none", padding: "10px 22px", borderRadius: 8, fontWeight: 700 }}
            >
              通过并继续
            </button>
            <button
              onClick={() => {
                const reason = prompt("请填写拒绝原因：");
                if (reason !== null) act(() => api.reject(taskId, reason));
              }}
              disabled={busy}
              style={{ background: "#ef4444", color: "#fff", border: "none", padding: "10px 22px", borderRadius: 8, fontWeight: 700 }}
            >
              拒绝
            </button>
          </div>
        </div>
      )}

      <div style={{ background: "#fff", borderRadius: 12, padding: 20, border: "1px solid #e5e7f0" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <h3>镜头列表</h3>
          {reviewable && (
            <button
              onClick={() => act(async () => {
                const d = await api.draftShot(taskId);
                const narrator = prompt("旁白：", d.narrator) ?? d.narrator;
                const imagePrompt = prompt("画面提示词：", d.image_prompt) ?? d.image_prompt;
                await api.addShot(taskId, { narrator, image_prompt: imagePrompt });
              })}
              disabled={busy}
              style={{ background: "#4f46e5", color: "#fff", border: "none", padding: "8px 16px", borderRadius: 8, fontWeight: 600 }}
            >
              + 新增镜头
            </button>
          )}
        </div>

        <div style={{ display: "grid", gap: 12 }}>
          {(task.shots || []).map((s, i) => (
            <div key={`${s.index}-${i}`} style={{ border: "1px solid #e5e7f0", borderRadius: 10, padding: 14 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                <span style={{ fontWeight: 700 }}>镜头 {i + 1}</span>
                <span style={{ fontSize: 12, color: "#6b7280" }}>
                  {s.image_ok ? "✓ 图" : "…图"} · {s.audio_ok ? "✓ 音" : "…音"}
                </span>
              </div>
              <div style={{ fontSize: 14, lineHeight: 1.6 }}>
                <div>
                  <strong>旁白：</strong>
                  <span style={{ color: "#374151" }}>{s.narrator}</span>
                </div>
                <div style={{ marginTop: 4 }}>
                  <strong>画面：</strong>
                  <span style={{ color: "#6b7280" }}>{s.image_prompt}</span>
                </div>
              </div>
              {(s.image_file || s.audio_file) && (
                <div style={{ display: "flex", gap: 12, marginTop: 8, alignItems: "center", flexWrap: "wrap" }}>
                  {s.image_file && (
                    <img src={assetUrl(task.run_dir, s.image_file)} alt="shot" style={{ width: 180, height: "auto", borderRadius: 6, border: "1px solid #e5e7f0" }} />
                  )}
                  {s.audio_file && (
                    <audio controls src={assetUrl(task.run_dir, s.audio_file)} style={{ height: 36 }} />
                  )}
                </div>
              )}
              {reviewable && (
                <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                  <button
                    onClick={() => act(async () => {
                      const narrator = prompt("修改旁白：", s.narrator) ?? s.narrator;
                      const imagePrompt = prompt("修改画面提示词：", s.image_prompt) ?? s.image_prompt;
                      await api.editShot(taskId, { index: s.index, narrator, image_prompt: imagePrompt });
                    })}
                    disabled={busy}
                    style={{ padding: "6px 14px", borderRadius: 6, border: "1px solid #d1d5db", background: "#fff" }}
                  >
                    编辑
                  </button>
                  <button
                    onClick={() => act(() => api.regen(taskId, { shots: [s.index], assets: s.image_ok && s.audio_ok ? [] : ["image", "audio"], prompts: {} }))}
                    disabled={busy}
                    style={{ padding: "6px 14px", borderRadius: 6, border: "1px solid #d1d5db", background: "#fff" }}
                  >
                    重做
                  </button>
                  <button
                    onClick={() => act(() => api.deleteShot(taskId, s.index))}
                    disabled={busy}
                    style={{ padding: "6px 14px", borderRadius: 6, border: "1px solid #fecaca", background: "#fff", color: "#b91c1c" }}
                  >
                    删除
                  </button>
                </div>
              )}
            </div>
          ))}
          {(!task.shots || task.shots.length === 0) && <p style={{ color: "#9ca3af" }}>暂无镜头</p>}
        </div>
      </div>

      {error && <div style={{ color: "#ef4444", marginTop: 12 }}>{error}</div>}
      {running && <p style={{ color: "#6b7280", marginTop: 12 }}>任务运行中，自动刷新中…</p>}
    </div>
  );
}
