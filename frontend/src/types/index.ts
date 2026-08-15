export interface Shot {
  index: number;
  narrator: string;
  image_prompt: string;
  image_ok: boolean;
  audio_ok: boolean;
  image_file: string | null;
  audio_file: string | null;
}

export interface Approval {
  id: number;
  step: string;
  action: string;
  detail: string;
  created_at: string;
}

export interface Task {
  id: number;
  topic: string;
  mode: string;
  status: string;
  current_step: string;
  run_dir: string | null;
  video_path: string | null;
  error: string | null;
  created_at: string;
  updated_at: string;
  shots: Shot[];
  approvals?: Approval[];
}

export interface Template {
  id: number;
  name: string;
  description: string;
  category: string;
  is_builtin: boolean;
  config: Record<string, unknown>;
  created_at: string;
}

export interface Provider {
  id: number;
  ptype: "llm" | "image" | "tts";
  name: string;
  provider: string;
  model: string;
  base_url: string;
  api_key_masked: string;
  is_builtin: boolean;
  enabled: boolean;
}

export interface VoiceInfo {
  voices: string[];
}

export interface BgmInfo {
  tracks: string[];
}
