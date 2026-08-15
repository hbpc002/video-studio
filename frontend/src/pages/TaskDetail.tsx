import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, assetUrl } from "../api/client";
import type { Task } from "../types";

const STATUS_LABELS: Record<string, string> = {
  queued: "排队中", running: "生成中", awaiting_review: "待审核",
  completed: "已完成", failed: "失败", cancelled: "已取消",
};

const STEPS: Record<string, string> = {
  draft: "剧本", script: "剧本", images: "配图", tts: "配音",
  compose: "合成", bgm_merge: "背景音乐", done: "完成",
};

export default function TaskDetail() {
  const { id } = useParams();
  const taskId = Number(id);
  const [task, setTask] = useState<Task | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [regenShot, setRegenShot] = useState<number | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const openReject = () => { (document.getElementById("reject-dialog") as HTMLDialogElement)?.showModal(); };
  const openRegen = (idx: number) => { setRegenShot(idx); setTimeout(() => (document.getElementById("regen-dialog") as HTMLDialogElement)?.showModal(), 0); };

  const load = useCallback(async () => {
    try { setTask(await api.getTask(taskId)); } catch { /* polling */ }
  }, [taskId]);

  useEffect(() => { load(); const iv = setInterval(load, 3000); return () => clearInterval(iv); }, [load]);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true); setError("");
    try { await fn(); await load(); } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };

  if (!task) return <div className="empty-state">加载中...</div>;

  const running = task.status === "queued" || task.status === "running";
  const reviewable = task.status === "awaiting_review";

  return (
    <div>
      {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
        <div>
          <h1 style={{ fontSize: 22 }}>{task.topic}</h1>
          <div style={{ color: "var(--gray-500)", fontSize: 13, marginTop: 4 }}>
            #{task.id} · {task.mode === "manual" ? "手动审核" : "全自动"} · {task.shots?.length ?? 0} 镜头 · {new Date(task.created_at).toLocaleString()}
          </div>
        </div>
        <div style={{ textAlign: "right" }}>
          <span className={`badge badge-${task.status === "awaiting_review" ? "review" : task.status === "completed" ? "completed" : task.status === "failed" ? "failed" : task.status === "queued" ? "queued" : "running"}`}>
            {STATUS_LABELS[task.status] || task.status}
          </span>
          {task.current_step && <div style={{ color: "var(--gray-500)", fontSize: 13, marginTop: 6 }}>阶段: {STEPS[task.current_step] || task.current_step}</div>}
        </div>
      </div>

      {/* Error alert */}
      {task.error && <div className="alert alert-error">{task.error}</div>}

      {/* Completed video */}
      {task.status === "completed" && task.video_path && (
        <div className="card" style={{ marginBottom: 16 }}>
          <div className="card-header"><h3>成片预览</h3></div>
          <video controls className="video-player" src={assetUrl(task.run_dir, task.video_path)} />
          <div style={{ marginTop: 12, display: "flex", gap: 10 }}>
            <a href={assetUrl(task.run_dir, task.video_path)} download className="btn btn-primary btn-sm">下载视频</a>
          </div>
        </div>
      )}

      {/* Review banner */}
      {reviewable && (
        <div className="review-banner">
          <h3>待你审核 — {STEPS[task.current_step] || task.current_step}</h3>
          <div className="actions">
            <button onClick={() => act(() => api.approve(taskId))} disabled={busy} className="btn btn-success">通过并继续</button>
            <button onClick={openReject} disabled={busy} className="btn btn-danger">拒绝</button>
          </div>
        </div>
      )}

      {/* Reject dialog */}
      <dialog id="reject-dialog" style={{ border: "1px solid var(--gray-200)", borderRadius: 12, padding: 24, maxWidth: 400 }}>
        <h3 style={{ marginBottom: 12 }}>拒绝原因</h3>
        <textarea className="form-input" style={{ minHeight: 100 }} value={rejectReason} onChange={e => setRejectReason(e.target.value)} placeholder="描述需要修改的地方…" />
        <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
          <button onClick={() => act(() => api.reject(taskId, rejectReason))} disabled={busy || !rejectReason.trim()} className="btn btn-danger">确认拒绝</button>
          <button onClick={() => (document.getElementById("reject-dialog") as HTMLDialogElement)?.close()} className="btn btn-outline">取消</button>
        </div>
      </dialog>

      {/* Shots */}
      <div className="card">
        <div className="card-header">
          <h3>镜头列表</h3>
          {reviewable && (
            <button onClick={() => act(async () => {
              const d = await api.draftShot(taskId);
              const narrator = prompt("旁白：", d.narrator) ?? d.narrator;
              const ip = prompt("画面提示词：", d.image_prompt) ?? d.image_prompt;
              await api.addShot(taskId, { narrator, image_prompt: ip });
            })} disabled={busy} className="btn btn-primary btn-sm">+ 新增镜头</button>
          )}
        </div>

        <div style={{ display: "grid", gap: 12 }}>
          {(task.shots || []).map((s, i) => (
            <div key={`${s.index}-${i}`} className="shot-card">
              <div className="shot-card-header">
                <span style={{ fontWeight: 700 }}>镜头 {i + 1}</span>
                <span className="badge" style={{ background: s.image_ok && s.audio_ok ? "#d1fae5" : "#fef3c7", color: s.image_ok && s.audio_ok ? "#065f46" : "#92400e" }}>
                  {s.image_ok ? "✓ 图" : "…图"} · {s.audio_ok ? "✓ 音" : "…音"}
                </span>
              </div>
              <div className="shot-card-body">
                <div><strong>旁白：</strong><span style={{ color: "var(--gray-700)" }}>{s.narrator}</span></div>
                <div style={{ marginTop: 4 }}><strong>画面：</strong><span style={{ color: "var(--gray-500)" }}>{s.image_prompt}</span></div>
              </div>
              {(s.image_file || s.audio_file) && (
                <div style={{ display: "flex", gap: 12, marginTop: 8, alignItems: "center", flexWrap: "wrap" }}>
                  {s.image_file && <img src={assetUrl(task.run_dir, s.image_file)} alt="shot" style={{ width: 180, borderRadius: 6, border: "1px solid var(--gray-200)" }} />}
                  {s.audio_file && <audio controls src={assetUrl(task.run_dir, s.audio_file)} style={{ height: 36 }} />}
                </div>
              )}
              {reviewable && (
                <div className="shot-card-actions">
                  <button onClick={() => act(async () => {
                    const narrator = prompt("修改旁白：", s.narrator) ?? s.narrator;
                    const ip = prompt("修改画面提示词：", s.image_prompt) ?? s.image_prompt;
                    await api.editShot(taskId, { index: s.index, narrator, image_prompt: ip });
                  })} disabled={busy} className="btn btn-outline btn-sm">编辑</button>
                  <button onClick={() => openRegen(s.index)} disabled={busy} className="btn btn-outline btn-sm">重做</button>
                  <button onClick={() => act(() => api.deleteShot(taskId, s.index))} disabled={busy} className="btn btn-outline btn-sm" style={{ color: "var(--danger)", borderColor: "#fecaca" }}>删除</button>
                </div>
              )}
            </div>
          ))}
          {(!task.shots || task.shots.length === 0) && <div className="empty-state">暂无镜头</div>}
        </div>
      </div>

      {/* Regen dialog */}
      <dialog id="regen-dialog" style={{ border: "1px solid var(--gray-200)", borderRadius: 12, padding: 24, maxWidth: 400 }}>
        <h3 style={{ marginBottom: 12 }}>重做镜头 {regenShot !== null ? regenShot : ""}</h3>
        <p style={{ color: "var(--gray-500)", fontSize: 14, marginBottom: 12 }}>将重新生成该镜头的配图和配音。</p>
        <div style={{ display: "flex", gap: 8 }}>
          <button onClick={() => regenShot !== null && act(() => api.regen(taskId, { shots: [regenShot], assets: ["image", "audio"], prompts: {} }))} disabled={busy} className="btn btn-warning" style={{ background: "var(--warning)", color: "#fff", border: "none" }}>确认重做</button>
          <button onClick={() => (document.getElementById("regen-dialog") as HTMLDialogElement)?.close()} className="btn btn-outline">取消</button>
        </div>
      </dialog>

      {error && <div className="alert alert-error" style={{ marginTop: 12 }}>{error}</div>}
      {running && <div className="alert alert-info" style={{ marginTop: 12 }}>任务运行中，自动刷新中…</div>}
    </div>
  );
}