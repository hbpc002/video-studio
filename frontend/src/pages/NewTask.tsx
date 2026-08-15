import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { Provider, Template, VoiceInfo, BgmInfo } from "../types";

export default function NewTask() {
  const navigate = useNavigate();
  const [templates, setTemplates] = useState<Template[]>([]);
  const [providers, setProviders] = useState<Provider[]>([]);
  const [voices, setVoices] = useState<VoiceInfo>({ voices: [] });
  const [bgm, setBgm] = useState<BgmInfo>({ tracks: [] });

  const [topic, setTopic] = useState("");
  const [mode, setMode] = useState<"auto" | "manual">("auto");
  const [templateId, setTemplateId] = useState<number | null>(null);
  const [shots, setShots] = useState(6);
  const [voice, setVoice] = useState("zh-CN-XiaoxiaoNeural");
  const [llmProvider, setLlmProvider] = useState<number | null>(null);
  const [imageProvider, setImageProvider] = useState<number | null>(null);
  const [ttsProvider, setTtsProvider] = useState<number | null>(null);
  const [bgmMode, setBgmMode] = useState<"random" | "exact">("random");
  const [bgmTrack, setBgmTrack] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.listTemplates(), api.listProviders(), api.voices(), api.bgmTracks()]).then(
      ([t, p, v, b]) => {
        setTemplates(t);
        setProviders(p);
        setVoices(v);
        setBgm(b);
      }
    );
  }, []);

  const applyTemplate = (t: Template) => {
    setTemplateId(t.id);
    const c = t.config as { width?: number; height?: number; fps?: number; zoom?: number; shots?: number };
    if (c.shots) setShots(c.shots);
  };

  const submit = async () => {
    if (!topic.trim()) {
      setError("请输入主题");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const t = await api.createTask({
        topic: topic.trim(),
        mode,
        template_id: templateId,
        shots,
        voice,
        llm_provider_id: llmProvider,
        image_provider_id: imageProvider,
        tts_provider_id: ttsProvider,
        bgm_mode: bgmMode,
        bgm_track: bgmTrack,
      });
      navigate(`/tasks/${t.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSubmitting(false);
    }
  };

  const inputStyle: React.CSSProperties = {
    width: "100%",
    padding: "10px 12px",
    border: "1px solid #d1d5db",
    borderRadius: 8,
    fontSize: 15,
    marginTop: 6,
  };
  const labelStyle: React.CSSProperties = { display: "block", marginTop: 16, fontWeight: 600, fontSize: 14 };

  return (
    <div>
      <h1 style={{ fontSize: 22, marginBottom: 20 }}>新建视频</h1>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 24 }}>
        <div style={{ background: "#fff", borderRadius: 12, padding: 24, border: "1px solid #e5e7f0" }}>
          <h3 style={{ marginBottom: 8 }}>1. 选择模板</h3>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
            {templates.map((t) => (
              <button
                key={t.id}
                onClick={() => applyTemplate(t)}
                style={{
                  border: templateId === t.id ? "2px solid #4f46e5" : "1px solid #e5e7f0",
                  borderRadius: 8,
                  padding: 12,
                  textAlign: "left",
                  background: templateId === t.id ? "#eef2ff" : "#fff",
                }}
              >
                <div style={{ fontWeight: 700 }}>{t.name}</div>
                <div style={{ color: "#6b7280", fontSize: 12, marginTop: 4 }}>{t.description}</div>
              </button>
            ))}
          </div>
        </div>

        <div style={{ background: "#fff", borderRadius: 12, padding: 24, border: "1px solid #e5e7f0" }}>
          <h3 style={{ marginBottom: 8 }}>2. 视频内容</h3>
          <label style={labelStyle}>主题 *</label>
          <input style={inputStyle} value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="例如：深夜书房的灯光" />
          <label style={labelStyle}>镜头数量</label>
          <input style={inputStyle} type="number" min={1} max={20} value={shots} onChange={(e) => setShots(Number(e.target.value))} />
          <label style={labelStyle}>配音声音</label>
          <select style={inputStyle} value={voice} onChange={(e) => setVoice(e.target.value)}>
            {voices.voices.map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </select>
          <label style={labelStyle}>背景音乐</label>
          <div style={{ display: "flex", gap: 8, marginTop: 6 }}>
            <button onClick={() => setBgmMode("random")} style={{ padding: "8px 14px", borderRadius: 8, border: bgmMode === "random" ? "2px solid #4f46e5" : "1px solid #d1d5db", background: bgmMode === "random" ? "#eef2ff" : "#fff" }}>
              随机
            </button>
            <button onClick={() => setBgmMode("exact")} style={{ padding: "8px 14px", borderRadius: 8, border: bgmMode === "exact" ? "2px solid #4f46e5" : "1px solid #d1d5db", background: bgmMode === "exact" ? "#eef2ff" : "#fff" }}>
              指定曲目
            </button>
          </div>
          {bgmMode === "exact" && (
            <select style={{ ...inputStyle, marginTop: 8 }} value={bgmTrack} onChange={(e) => setBgmTrack(e.target.value)}>
              <option value="">选择 BGM...</option>
              {bgm.tracks.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      <div style={{ background: "#fff", borderRadius: 12, padding: 24, border: "1px solid #e5e7f0", marginTop: 16 }}>
        <h3 style={{ marginBottom: 8 }}>3. 生成模式与模型</h3>
        <div style={{ display: "flex", gap: 8 }}>
          <button onClick={() => setMode("auto")} style={{ padding: "10px 20px", borderRadius: 8, border: mode === "auto" ? "2px solid #4f46e5" : "1px solid #d1d5db", background: mode === "auto" ? "#eef2ff" : "#fff" }}>
            全自动生成
          </button>
          <button onClick={() => setMode("manual")} style={{ padding: "10px 20px", borderRadius: 8, border: mode === "manual" ? "2px solid #4f46e5" : "1px solid #d1d5db", background: mode === "manual" ? "#eef2ff" : "#fff" }}>
            手动逐步审核
          </button>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 16, marginTop: 16 }}>
          <div>
            <label style={labelStyle}>剧本模型</label>
            <select style={inputStyle} value={llmProvider ?? ""} onChange={(e) => setLlmProvider(e.target.value ? Number(e.target.value) : null)}>
              <option value="">默认</option>
              {providers.filter((p) => p.ptype === "llm").map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label style={labelStyle}>生图模型</label>
            <select style={inputStyle} value={imageProvider ?? ""} onChange={(e) => setImageProvider(e.target.value ? Number(e.target.value) : null)}>
              <option value="">默认</option>
              {providers.filter((p) => p.ptype === "image").map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label style={labelStyle}>配音服务</label>
            <select style={inputStyle} value={ttsProvider ?? ""} onChange={(e) => setTtsProvider(e.target.value ? Number(e.target.value) : null)}>
              <option value="">默认</option>
              {providers.filter((p) => p.ptype === "tts").map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
        </div>
        {error && <div style={{ color: "#ef4444", marginTop: 12 }}>{error}</div>}
        <button
          onClick={submit}
          disabled={submitting}
          style={{ marginTop: 20, background: "#4f46e5", color: "#fff", border: "none", padding: "12px 32px", borderRadius: 8, fontSize: 16, fontWeight: 700, opacity: submitting ? 0.6 : 1 }}
        >
          {submitting ? "创建中..." : "开始生成"}
        </button>
      </div>
    </div>
  );
}
