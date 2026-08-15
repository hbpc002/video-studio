import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Provider } from "../types";

const PTYPE_LABELS: Record<string, string> = {
  llm: "剧本模型",
  image: "生图模型",
  tts: "配音服务",
};

const PTYPES = ["llm", "image", "tts"] as const;

export default function SettingsPage() {
  const [providers, setProviders] = useState<Provider[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({
    ptype: "llm" as Provider["ptype"],
    name: "",
    provider: "",
    model: "",
    base_url: "",
    api_key: "",
  });
  const [error, setError] = useState("");

  const load = () => api.listProviders().then(setProviders).catch(() => {});
  useEffect(() => {
    load();
  }, []);

  const submit = async () => {
    setError("");
    try {
      await api.createProvider(form);
      setShowForm(false);
      setForm({ ptype: "llm", name: "", provider: "", model: "", base_url: "", api_key: "" });
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const inputStyle: React.CSSProperties = {
    width: "100%",
    padding: "10px 12px",
    border: "1px solid #d1d5db",
    borderRadius: 8,
    fontSize: 14,
    marginTop: 6,
    fontFamily: "inherit",
  };

  return (
    <div>
      <h1 style={{ fontSize: 22, marginBottom: 20 }}>模型与服务设置</h1>
      {PTYPES.map((pt) => (
        <div key={pt} style={{ background: "#fff", borderRadius: 12, padding: 20, border: "1px solid #e5e7f0", marginBottom: 16 }}>
          <h3 style={{ marginBottom: 8 }}>{PTYPE_LABELS[pt]}</h3>
          <div style={{ display: "grid", gap: 8 }}>
            {providers.filter((p) => p.ptype === pt).map((p) => (
              <div key={p.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", border: "1px solid #e5e7f0", borderRadius: 8, padding: "10px 14px" }}>
                <div>
                  <span style={{ fontWeight: 700 }}>{p.name}</span>
                  <span style={{ color: "#6b7280", fontSize: 13, marginLeft: 10 }}>{p.provider} · {p.model}</span>
                  {p.is_builtin && (
                    <span style={{ background: "#eef2ff", color: "#4338ca", fontSize: 11, padding: "2px 8px", borderRadius: 999, marginLeft: 8 }}>内置</span>
                  )}
                </div>
                <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
                  <span style={{ color: "#6b7280", fontSize: 12 }}>
                    {p.enabled ? "已启用" : "已停用"} · {p.api_key_masked}
                  </span>
                  {!p.is_builtin && (
                    <>
                      <button
                        onClick={async () => {
                          await api.updateProvider(p.id, { enabled: !p.enabled });
                          load();
                        }}
                        style={{ background: "none", border: "1px solid #d1d5db", borderRadius: 6, padding: "4px 10px", fontSize: 12 }}
                      >
                        {p.enabled ? "停用" : "启用"}
                      </button>
                      <button
                        onClick={async () => {
                          if (confirm(`删除「${p.name}」？`)) {
                            await api.deleteProvider(p.id);
                            load();
                          }
                        }}
                        style={{ background: "none", border: "1px solid #fecaca", borderRadius: 6, padding: "4px 10px", fontSize: 12, color: "#b91c1c" }}
                      >
                        删除
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))}
            {providers.filter((p) => p.ptype === pt).length === 0 && <p style={{ color: "#9ca3af" }}>暂无配置，使用内置默认</p>}
          </div>
        </div>
      ))}

      <div style={{ background: "#fff", borderRadius: 12, padding: 20, border: "1px solid #e5e7f0" }}>
        <h3 style={{ marginBottom: 12 }}>添加自定义 Provider</h3>
        {!showForm ? (
          <button
            onClick={() => setShowForm(true)}
            style={{ background: "#4f46e5", color: "#fff", border: "none", padding: "10px 22px", borderRadius: 8, fontWeight: 600 }}
          >
            + 添加
          </button>
        ) : (
          <div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
              <div>
                <label style={{ display: "block", fontWeight: 600, fontSize: 14 }}>类型</label>
                <select
                  style={inputStyle}
                  value={form.ptype}
                  onChange={(e) => setForm({ ...form, ptype: e.target.value as Provider["ptype"] })}
                >
                  <option value="llm">剧本模型 (LLM)</option>
                  <option value="image">生图模型</option>
                  <option value="tts">配音服务 (TTS)</option>
                </select>
              </div>
              <div>
                <label style={{ display: "block", fontWeight: 600, fontSize: 14 }}>显示名称 *</label>
                <input style={inputStyle} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="例如：我的 DALL-E" />
              </div>
              <div>
                <label style={{ display: "block", fontWeight: 600, fontSize: 14 }}>服务商 (provider)</label>
                <input style={inputStyle} value={form.provider} onChange={(e) => setForm({ ...form, provider: e.target.value })} placeholder="openai / deepseek / edge-tts ..." />
              </div>
              <div>
                <label style={{ display: "block", fontWeight: 600, fontSize: 14 }}>模型 (model)</label>
                <input style={inputStyle} value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder="gpt-4o / dall-e-3 ..." />
              </div>
              <div>
                <label style={{ display: "block", fontWeight: 600, fontSize: 14 }}>Base URL</label>
                <input style={inputStyle} value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} placeholder="留空使用默认" />
              </div>
              <div>
                <label style={{ display: "block", fontWeight: 600, fontSize: 14 }}>API Key</label>
                <input style={inputStyle} type="password" value={form.api_key} onChange={(e) => setForm({ ...form, api_key: e.target.value })} placeholder="加密存储" />
              </div>
            </div>
            {error && <div style={{ color: "#ef4444", marginTop: 10 }}>{error}</div>}
            <div style={{ display: "flex", gap: 10, marginTop: 16 }}>
              <button onClick={submit} style={{ background: "#4f46e5", color: "#fff", border: "none", padding: "10px 22px", borderRadius: 8, fontWeight: 600 }}>
                保存
              </button>
              <button onClick={() => setShowForm(false)} style={{ background: "#fff", border: "1px solid #d1d5db", padding: "10px 22px", borderRadius: 8 }}>
                取消
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
