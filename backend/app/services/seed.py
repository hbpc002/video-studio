"""Seed built-in templates and default providers on first run."""

from __future__ import annotations

import os

from sqlalchemy.orm import Session

from app.models import Provider, Template

BUILTIN_TEMPLATES: list[dict] = [
    {
        "name": "横屏 1080p",
        "description": "通用横屏短视频，1920x1080 30fps",
        "category": "横屏",
        "config": {"width": 1920, "height": 1080, "fps": 30, "zoom": 1.08, "shots": 6},
    },
    {
        "name": "竖屏 1080p",
        "description": "抖音/短视频竖屏，1080x1920 30fps",
        "category": "竖屏",
        "config": {"width": 1080, "height": 1920, "fps": 30, "zoom": 1.08, "shots": 6},
    },
    {
        "name": "方屏",
        "description": "社交平台方屏，1080x1080 30fps",
        "category": "方屏",
        "config": {"width": 1080, "height": 1080, "fps": 30, "zoom": 1.08, "shots": 5},
    },
    {
        "name": "极简竖屏",
        "description": "极简风格竖屏，24fps 慢推",
        "category": "竖屏",
        "config": {"width": 1080, "height": 1920, "fps": 24, "zoom": 1.06, "shots": 5},
    },
]


def seed_defaults(db: Session) -> None:
    """Insert built-in templates and providers if the tables are empty."""
    if db.query(Template).count() == 0:
        for t in BUILTIN_TEMPLATES:
            db.add(Template(name=t["name"], description=t["description"], category=t["category"], is_builtin=True, config=t["config"]))

    if db.query(Provider).count() == 0:
        db.add_all(
            [
                Provider(
                    ptype="llm",
                    name="Agnes (默认)",
                    provider="openai",
                    model="agnes-2.5-flash",
                    base_url=os.environ.get("OPENAI_BASE_URL", ""),
                    api_key_enc="",
                    is_builtin=True,
                ),
                Provider(
                    ptype="image",
                    name="Agnes Image (默认)",
                    provider="openai",
                    model="agnes-image-2.1-flash",
                    base_url=os.environ.get("OPENAI_BASE_URL", ""),
                    api_key_enc="",
                    is_builtin=True,
                ),
                Provider(
                    ptype="tts",
                    name="Edge TTS (默认)",
                    provider="edge_tts",
                    model="zh-CN-XiaoxiaoNeural",
                    base_url="",
                    api_key_enc="",
                    is_builtin=True,
                ),
            ]
        )
    db.commit()
