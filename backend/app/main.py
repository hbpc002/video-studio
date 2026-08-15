"""Video Studio backend — FastAPI application entrypoint."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import providers, tasks, templates
from app.config import BGM_DIR, OUTPUT_DIR
from app.database import SessionLocal, init_db
from app.services.seed import seed_defaults
from app.services.tasks import poll_loop

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Video Studio", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed_defaults(db)
    poller = asyncio.create_task(poll_loop())
    yield
    poller.cancel()


app.router.lifespan_context = lifespan

app.include_router(tasks.router)
app.include_router(templates.router)
app.include_router(providers.router)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/voices")
def voices() -> dict:
    """List available TTS voices (cached edge-tts Chinese voices)."""
    return {"voices": _ZH_VOICES}


_ZH_VOICES = [
    "zh-CN-XiaoxiaoNeural",
    "zh-CN-XiaoyiNeural",
    "zh-CN-YunjianNeural",
    "zh-CN-YunxiNeural",
    "zh-CN-YunxiaNeural",
    "zh-CN-YunyangNeural",
    "zh-CN-liaoning-XiaobeiNeural",
    "zh-CN-shaanxi-XiaoniNeural",
    "zh-HK-HiuGaaiNeural",
    "zh-HK-HiuMaanNeural",
    "zh-HK-WanLungNeural",
    "zh-TW-HsiaoChenNeural",
    "zh-TW-HsiaoYuNeural",
    "zh-TW-YunJheNeural",
]


@app.get("/api/bgm/tracks")
def bgm_tracks() -> dict:
    """List BGM mp3 files available in the BGM dir."""
    tracks: list[str] = []
    if BGM_DIR.is_dir():
        tracks = sorted(p.name for p in BGM_DIR.glob("*.mp3"))
    return {"tracks": tracks}


# Mount the output dir for direct asset preview/download.
# The backend serves /assets/<run_dir>/<file> mapped to OUTPUT_DIR/<run_dir>/<file>.
@app.get("/api/assets/{run_dir:path}/{filename:path}")
def asset(run_dir: str, filename: str) -> Path:
    from fastapi.responses import FileResponse

    base = OUTPUT_DIR.resolve()
    target = (base / run_dir / filename).resolve()
    if not str(target).startswith(str(base)):
        from fastapi import HTTPException

        raise HTTPException(400, "invalid path")
    if not target.is_file():
        from fastapi import HTTPException

        raise HTTPException(404, "asset not found")
    return FileResponse(target)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8080, reload=True)
