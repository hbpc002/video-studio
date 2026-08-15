import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Template } from "../types";

export default function TemplatesPage() {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("通用");
  const [config, setConfig] = useState("{\n  \"width\": 1920,\n  \"height\": 1080,\n  \"fps\": 30,\n  \"zoom\": 0.12\n}");
  const [error, setError] = useState("");

  const load = () => api.listTemplates().then(setTemplates).catch(() => {});
  useEffect(() => {
    load();
  }, []);

  const submit = async () => {
    setError("");
    let parsed;
    try {
      parsed = JSON.parse(config);
    } catch {
      setError("画布配置不是合法 JSON");
      return;
    }
    try {
      await api.createTemplate({ name, description, category, config: parsed });
      setName("");
      setDescription("");
      await load();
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
      <h1 style={{ fontSize: 22, marginBottom: 20 }}>视频模板</h1>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 24 }}>
        <div>
          <h3 style={{ marginBottom: 8 }}>内置 / 已保存模板</h3>
          <div style={{ display: "grid", gap: 8 }}>
            {templates.map((t) => (
              <div key={t.id} style={{ background: "#fff", borderRadius: 10, padding: 14, border: "1px solid #e5e7f0" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <div>
                    <span style={{ fontWeight: 700 }}>{t.name}</span>
                    {t.is_builtin ? (
                      <span style={{ background: "#eef2ff", color: "#4338ca", fontSize: 11, padding: "2px 8px", borderRadius: 999, marginLeft: 8 }}>内置</span>
                    ) : (
                      <button
                        onClick={async () => {
                          if (confirm(`删除模板「${t.name}」？`)) {
                            await api.deleteTemplate(t.id);
                            load();
                          }
                        }}
                        style={{ color: "#b91c1c", fontSize: 12, marginLeft: 8, background: "none", border: "none" }}
                      >
                        删除
                      </button>
                    )}
                  </div>
                  <span style={{ color: "#6b7280", fontSize: 12 }}>{t.category}</span>
                </div>
                <div style={{ color: "#6b7280", fontSize: 13, marginTop: 4 }}>{t.description}</div>
                <div style={{ color: "#9ca3af", fontSize: 12, marginTop: 4 }}>
                  {JSON.stringify(t.config)}
                </div>
              </div>
            ))}
            {templates.length === 0 && <p style={{ color: "#9ca3af" }}>暂无模板</p>}
          </div>
        </div>

        <div style={{ background: "#fff", borderRadius: 12, padding: 24, border: "1px solid #e5e7f0", alignSelf: "start" }}>
          <h3 style={{ marginBottom: 8 }}>新建模板</h3>
          <label style={{ display: "block", fontWeight: 600, fontSize: 14, marginTop: 10 }}>名称 *</label>
          <input style={inputStyle} value={name} onChange={(e) => setName(e.target.value)} placeholder="例如：电影宽幅" />
          <label style={{ display: "block", fontWeight: 600, fontSize: 14, marginTop: 10 }}>描述</label>
          <input style={inputStyle} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="模板的用途" />
          <label style={{ display: "block", fontWeight: 600, fontSize: 14, marginTop: 10 }}>分类</label>
          <input style={inputStyle} value={category} onChange={(e) => setCategory(e.target.value)} placeholder="例如：横屏 / 竖屏 / 方屏" />
          <label style={{ display: "block", fontWeight: 600, fontSize: 14, marginTop: 10 }}>画布配置 (JSON)</label>
          <textarea
            style={{ ...inputStyle, minHeight: 140, fontFamily: "monospace" }}
            value={config}
            onChange={(e) => setConfig(e.target.value)}
          />
          {error && <div style={{ color: "#ef4444", marginTop: 8 }}>{error}</div>}
          <button
            onClick={submit}
            style={{ marginTop: 14, background: "#4f46e5", color: "#fff", border: "none", padding: "10px 24px", borderRadius: 8, fontWeight: 600 }}
          >
            保存模板
          </button>
        </div>
      </div>
    </div>
  );
}
