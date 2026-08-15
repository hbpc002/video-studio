"""Pydantic schemas for the video studio API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# ---- Tasks ----


class ShotCreate(BaseModel):
    narrator: str
    image_prompt: str = ""


class ShotView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    index: int
    narrator: str
    image_prompt: str
    image_ok: bool
    audio_ok: bool
    image_file: str | None = None
    audio_file: str | None = None


class TaskCreate(BaseModel):
    topic: str = Field(..., min_length=1)
    mode: Literal["auto", "manual"] = "auto"
    template_id: int | None = None
    # Canvas overrides (None = use template config or built-in default).
    shots: int | None = None
    width: int | None = None
    height: int | None = None
    fps: int | None = None
    zoom: float | None = None
    voice: str | None = None
    llm_provider_id: int | None = None
    image_provider_id: int | None = None
    tts_provider_id: int | None = None
    bgm_mode: Literal["random", "exact"] = "random"
    bgm_track: str = ""
    bgm_volume: float = 0.15


class TaskView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    topic: str
    mode: str
    status: str
    current_step: str
    run_dir: str | None = None
    video_path: str | None = None
    error: str | None = None
    created_at: Any
    updated_at: Any
    shots: list[ShotView] = []


class ApprovalView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    step: str
    action: str
    detail: str
    created_at: Any


class TaskDetail(TaskView):
    approvals: list[ApprovalView] = []


# ---- Review / edit actions ----


class ApproveRequest(BaseModel):
    pass


class RegenRequest(BaseModel):
    shots: list[int]
    assets: list[str] = Field(default=["image"], description="image | audio | image,audio")
    prompts: dict[str, str] = Field(default_factory=dict, description="overrides: {shot_index: new_image_prompt}")


class EditShotRequest(BaseModel):
    index: int
    narrator: str | None = None
    image_prompt: str | None = None


class AddShotRequest(BaseModel):
    narrator: str
    image_prompt: str = ""
    before_index: int | None = None  # insert before this shot; None = append


class DeleteShotRequest(BaseModel):
    index: int


class RejectRequest(BaseModel):
    reason: str = ""


# ---- Templates ----


class TemplateCreate(BaseModel):
    name: str
    description: str = ""
    category: str = "自定义"
    config: dict[str, Any] = Field(default_factory=dict)


class TemplateView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    category: str
    is_builtin: bool
    config: dict[str, Any]
    created_at: Any


class TemplateUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    category: str | None = None
    config: dict[str, Any] | None = None


# ---- Providers ----


class ProviderCreate(BaseModel):
    ptype: Literal["llm", "image", "tts"]
    name: str
    provider: str = ""
    model: str = ""
    base_url: str = ""
    api_key: str = ""
    enabled: bool = True


class ProviderUpdate(BaseModel):
    name: str | None = None
    provider: str | None = None
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    enabled: bool | None = None


class ProviderView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ptype: str
    name: str
    provider: str
    model: str
    base_url: str
    api_key_masked: str = ""
    is_builtin: bool
    enabled: bool
