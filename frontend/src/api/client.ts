import type { BgmInfo, Provider, Task, Template, VoiceInfo } from "../types";

const BASE = "/api";

async function req<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText}: ${body.slice(0, 200)}`);
  }
  return res.json() as Promise<T>;
}

// Tasks
export const api = {
  listTasks: () => req<Task[]>("/tasks"),
  getTask: (id: number) => req<Task>(`/tasks/${id}`),
  createTask: (payload: Record<string, unknown>) =>
    req<Task>("/tasks", { method: "POST", body: JSON.stringify(payload) }),
  approve: (id: number) => req<Task>(`/tasks/${id}/approve`, { method: "POST", body: "{}" }),
  regen: (id: number, payload: { shots: number[]; assets: string[]; prompts: Record<string, string> }) =>
    req<Task>(`/tasks/${id}/regen`, { method: "POST", body: JSON.stringify(payload) }),
  editShot: (id: number, payload: { index: number; narrator?: string; image_prompt?: string }) =>
    req<Task>(`/tasks/${id}/edit-shot`, { method: "POST", body: JSON.stringify(payload) }),
  addShot: (id: number, payload: { narrator: string; image_prompt: string }) =>
    req<Task>(`/tasks/${id}/add-shot`, { method: "POST", body: JSON.stringify(payload) }),
  deleteShot: (id: number, index: number) =>
    req<Task>(`/tasks/${id}/delete-shot`, { method: "POST", body: JSON.stringify({ index }) }),
  reject: (id: number, reason: string) =>
    req<Task>(`/tasks/${id}/reject`, { method: "POST", body: JSON.stringify({ reason }) }),
  draftShot: (id: number) => req<{ narrator: string; image_prompt: string }>(`/tasks/${id}/draft-shot`, { method: "POST" }),

  // Templates
  listTemplates: () => req<Template[]>("/templates"),
  createTemplate: (payload: Record<string, unknown>) =>
    req<Template>("/templates", { method: "POST", body: JSON.stringify(payload) }),
  deleteTemplate: (id: number) => req<{ ok: boolean }>(`/templates/${id}`, { method: "DELETE" }),

  // Providers
  listProviders: () => req<Provider[]>("/providers"),
  createProvider: (payload: Record<string, unknown>) =>
    req<Provider>("/providers", { method: "POST", body: JSON.stringify(payload) }),
  updateProvider: (id: number, payload: Record<string, unknown>) =>
    req<Provider>(`/providers/${id}`, { method: "PUT", body: JSON.stringify(payload) }),
  deleteProvider: (id: number) => req<{ ok: boolean }>(`/providers/${id}`, { method: "DELETE" }),

  // Misc
  voices: () => req<VoiceInfo>("/voices"),
  bgmTracks: () => req<BgmInfo>("/bgm/tracks"),
};

export const assetUrl = (runDir: string | null, filename: string): string => {
  if (!runDir) return "";
  return `/api/assets/${runDir.replace(/^\/+/, "")}/${encodeURIComponent(filename)}`;
};
