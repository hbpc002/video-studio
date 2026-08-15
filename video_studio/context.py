"""Configurable parameters for the video studio agent."""

from __future__ import annotations

import os
from dataclasses import dataclass, field, fields
from typing import Annotated

from video_studio import prompts


@dataclass(kw_only=True)
class Context:
    """The context for the video studio agent."""

    system_prompt: str = field(
        default=prompts.SYSTEM_PROMPT,
        metadata={
            "description": "The system prompt used to write the short-video narration script. "
            "Set the writing style and structure of the resulting video here."
        },
    )

    model: Annotated[str, {"__template_metadata__": {"kind": "llm"}}] = field(
        default="openai/agnes-2.5-flash",
        metadata={
            "description": "The language model used to generate the narration script. "
            "Format: provider/model-name."
        },
    )

    image_model: Annotated[str, {"__template_metadata__": {"kind": "llm"}}] = field(
        default="openai/agnes-image-2.1-flash",
        metadata={
            "description": "The image model used to generate each shot's background/illustration. "
            "Format: provider/model-name."
        },
    )

    voice: str = field(
        default="zh-CN-XiaoxiaoNeural",
        metadata={
            "description": "The TTS voice used for narration (edge-tts short name)."
        },
    )

    width: int = field(
        default=1920,
        metadata={"description": "Output video width in pixels."},
    )

    height: int = field(
        default=1080,
        metadata={"description": "Output video height in pixels."},
    )

    fps: int = field(
        default=30,
        metadata={"description": "Output video frame rate."},
    )

    zoom: float = field(
        default=1.08,
        metadata={"description": "Ken Burns zoom target (1.0 = no zoom)."},
    )

    shots: int = field(
        default=6,
        metadata={"description": "Number of narration shots / scenes to generate."},
    )

    subtitle_font: str = field(
        default="Noto Serif CJK SC",
        metadata={"description": "Font family name used by ffmpeg's subtitles filter (must exist in the container)."},
    )

    workdir: str = field(
        default="/app/output",
        metadata={"description": "Writable directory where generated videos are stored."},
    )

    bgm_dir: str = field(
        default="/app/bgm",
        metadata={"description": "Directory containing background music files (mp3)."},
    )

    bgm: str = field(
        default="",
        metadata={"description": "Explicit background music file path inside the container."},
    )

    bgm_volume: float = field(
        default=0.15,
        metadata={"description": "Background music volume (0..1)."},
    )

    def __post_init__(self) -> None:
        """Fetch env vars for attributes that were not passed as args."""
        for f in fields(self):
            if not f.init:
                continue

            if getattr(self, f.name) == f.default:
                setattr(self, f.name, os.environ.get(f.name.upper(), f.default))
