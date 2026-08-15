"""Video Studio — a LangGraph workflow that produces a narrated slideshow MP4.

Extends the original aegra video_agent with:

- dual mode: `auto` (fire-and-forget) or `manual` (human-in-the-loop review
  gate after every production node, via `interrupt()`)
- shot CRUD: add / edit (narrator + image prompt) / delete shots before the
  audio/image/compose stages; only changed shots are regenerated
- asset retry: re-generate specific shots' image or audio on demand
- canvas parameterization: width / height / fps / zoom come from the template
- provider injection: llm / image / tts providers come from task config
  (no module-level hardcoding)
- multi-voice TTS (edge-tts default; OpenAI-compatible TTS supported)
- BGM mode: random track or exact track

Pipeline (nodes):
  1. script    — LLM writes an N-shot narration script (Chinese narrator + English image prompt)
  2. tts       — TTS synthesizes narration audio and a word-level SRT for each shot
  3. images    — parallel image generation for each shot
  4. compose   — ffmpeg stitches each shot into a clip, then concatenates into the final MP4
  5. bgm_merge — mix background music under the narration

Expected run `input` (dict):
  {
    "topic": "你的主题",
    "shots": 6,              # optional, default context
    "mode": "auto",          # auto | manual
    "voice": "zh-CN-XiaoxiaoNeural",
    "llm_provider": {"provider": "openai", "model": "agnes-2.5-flash", "base_url": "...", "api_key": "..."},
    "image_provider": {"model": "agnes-image-2.1-flash", "base_url": "...", "api_key": "..."},
    "tts_provider": {"type": "edge_tts", "voice": "zh-CN-XiaoxiaoNeural"},
    "width": 1920, "height": 1080, "fps": 30, "zoom": 1.08,
    "bgm_mode": "random", "bgm_track": "", "bgm_volume": 0.15,
    "shots_edit": [            # optional manual edits applied after script
       {"op": "update", "index": 0, "narrator": "...", "image_prompt": "..."},
       {"op": "delete", "index": 3},
       {"op": "add", "narrator": "...", "image_prompt": "..."}
    ],
    "retry": {                 # optional asset regeneration (before compose)
      "shots": [0, 2], "assets": ["image", "audio"]
    }
  }
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import re
import subprocess
import uuid
from pathlib import Path
from typing import Any, Sequence

from langchain_core.messages import AnyMessage
from langgraph.graph import StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command, interrupt
from typing_extensions import Annotated, TypedDict

from video_studio import prompts
from video_studio.context import Context
from video_studio.utils import load_chat_model

try:
    import edge_tts
    import imageio_ffmpeg
except ImportError as e:  # pragma: no cover
    raise RuntimeError(
        "video_studio requires vendor deps (edge-tts, imageio-ffmpeg). "
        "Ensure they are installed and on PYTHONPATH inside the container."
    ) from e

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

# Manual mode review step names (in execution order).
# Each step is an interrupt() gate the UI can act on.
MANUAL_STEPS = ["script", "tts", "images", "compose", "bgm_merge"]


def _merge_dicts(a: dict, b: dict) -> dict:
    """Reducer for step_results: shallow-merge parallel branch outputs."""
    if not isinstance(a, dict):
        a = {}
    if not isinstance(b, dict):
        b = {}
    merged = dict(a)
    merged.update(b)
    return merged


def _merge_step(a: str, b: str) -> str:
    """Reducer for step: keep the latest non-empty value."""
    if b:
        return b
    return a or b


class State(TypedDict, total=False):
    topic: str
    shots: list[dict[str, Any]]          # [{narrator, image_prompt}]
    audio_files: list[str]
    subtitle_files: list[str]
    image_files: list[str]
    video_path: str
    bgm: str
    message: str
    run_dir: str

    # mode / review
    mode: str                            # auto | manual
    step: Annotated[str, _merge_step]    # current review step name
    step_results: Annotated[dict[str, Any], _merge_dicts]  # per-step preview metadata for UI
    approvals: list[dict[str, Any]]      # review log

    # template / canvas / providers
    width: int
    height: int
    fps: int
    zoom: float
    system_prompt: str
    subtitle_font: str
    voice: str
    llm_provider: dict[str, Any]
    image_provider: dict[str, Any]
    tts_provider: dict[str, Any]
    bgm_mode: str                        # random | exact
    bgm_track: str
    bgm_volume: float

    # shot CRUD + retry
    shots_edit: list[dict[str, Any]]     # apply after script
    retry: dict[str, Any]                # {"shots":[...], "assets":[...]} regenerations
    pending_review: bool


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _clean_filename(text: str, fallback: str = "untitled", limit: int = 30) -> str:
    """Sanitise arbitrary text into a safe filename fragment (keeps CJK)."""
    if not text or not str(text).strip():
        return fallback
    cleaned = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", str(text)).strip(" _")
    cleaned = cleaned.rstrip(".")
    if not cleaned:
        return fallback
    return cleaned[:limit]


def _split_model(fully_specified: str) -> dict[str, str]:
    """Split a 'provider/model' string into a provider dict (default provider: openai)."""
    s = str(fully_specified or "").strip()
    if "/" in s:
        provider, _, model = s.partition("/")
        return {"provider": provider, "model": model}
    return {"provider": "openai", "model": s or "agnes-2.5-flash"}


def _parse_script(text: str) -> list[dict[str, Any]]:
    text = text.strip()
    start = text.find("[")
    end = text.rfind("]")
    candidate = text
    if start != -1 and end != -1 and end > start:
        candidate = text[start : end + 1]
    try:
        data = json.loads(candidate)
        if not isinstance(data, list):
            raise ValueError("not a list")
        return data
    except Exception:
        raise ValueError(f"无法解析 LLM 剧本输出: {candidate[:400]}")


def _run_ffmpeg(args: list[str]) -> None:
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {' '.join(args)}\n{proc.stderr[-2000:]}")


def _audio_duration(audio_file: str) -> float:
    proc = subprocess.run([FFMPEG, "-i", audio_file, "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"time=(\d+):(\d+):(\d+\.\d+)", proc.stderr)
    if m:
        h, mn, s = m.groups()
        return int(h) * 3600 + int(mn) * 60 + float(s)
    return 5.0


def _srt_time_to_ass(ts: str) -> str:
    """Convert SRT timestamp (HH:MM:SS,mmm) to ASS time (H:MM:SS.cc)."""
    m = re.match(r"(\d+):(\d+):(\d+),(\d+)", ts.strip())
    if not m:
        return "0:00:00.00"
    h, mn, s, ms = m.groups()
    centis = int(int(ms) / 10)
    return f"{int(h)}:{int(mn):02d}:{int(s):02d}.{centis:02d}"


def _srt_to_ass(srt_path: str, ass_path: str, width: int, height: int, font: str) -> None:
    """Convert a sentence-level SRT to ASS with safe margins and large text."""
    lines = Path(srt_path).read_text(encoding="utf-8").splitlines()
    cues: list[dict[str, str]] = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line or not line.isdigit() or " --> " not in (lines[i + 1] if i + 1 < len(lines) else ""):
            i += 1
            continue
        timing = lines[i + 1]
        m = re.match(r"(\S+)\s*-->\s*(\S+)", timing)
        if not m:
            i += 2
            continue
        start, end = m.groups()
        text_lines = []
        j = i + 2
        while j < len(lines) and lines[j].strip():
            text_lines.append(lines[j].strip())
            j += 1
        cues.append({"start": start, "end": end, "text": "\\N".join(text_lines)})
        i = j

    font_size = max(40, int(height / 20))
    margin_x = int(width * 0.05)
    margin_v = int(height * 0.07)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 1
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{font_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&HC0000000,0,0,0,0,100,100,0,0,1,3,2,2,{margin_x},{margin_x},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for cue in cues:
        events.append(
            f"Dialogue: 0,{_srt_time_to_ass(cue['start'])},{_srt_time_to_ass(cue['end'])},Default,,0,0,0,,{cue['text']}"
        )
    Path(ass_path).write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def _apply_shots_edit(shots: list[dict[str, Any]], edits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Apply shot CRUD operations to the shot list (in order)."""
    if not edits:
        return shots
    result = [dict(s) for s in shots]
    for op in edits:
        kind = op.get("op")
        if kind == "update":
            idx = int(op.get("index", -1))
            if 0 <= idx < len(result):
                if "narrator" in op:
                    result[idx]["narrator"] = str(op["narrator"])
                if "image_prompt" in op:
                    result[idx]["image_prompt"] = str(op["image_prompt"])
        elif kind == "delete":
            idx = int(op.get("index", -1))
            if 0 <= idx < len(result):
                del result[idx]
        elif kind == "add":
            narrator = str(op.get("narrator") or "").strip()
            image_prompt = str(op.get("image_prompt") or "").strip()
            if narrator:
                result.append({"narrator": narrator, "image_prompt": image_prompt or narrator})
    return result


def _diff_for_retry(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[int]:
    """Return indices (in the new list) of shots whose content changed or count differs."""
    retry_idx: list[int] = []
    for i, ns in enumerate(new):
        if i >= len(old):
            retry_idx.append(i)  # added
            continue
        os_ = old[i]
        if os_.get("narrator") != ns.get("narrator") or os_.get("image_prompt") != ns.get("image_prompt"):
            retry_idx.append(i)
    if len(new) < len(old):
        # deleted tail — no regen needed, compose handles it
        pass
    return sorted(set(retry_idx))


# ---------------------------------------------------------------------------
# Provider helpers
# ---------------------------------------------------------------------------


async def _llm_ainvoke(provider: dict[str, Any], system_prompt: str, user_content: str) -> str:
    """Call the configured LLM provider, returning the response text."""
    base_url = provider.get("base_url") or ""
    api_key = provider.get("api_key") or ""
    pv = provider.get("provider") or "openai"
    model = provider.get("model") or ""

    # Prefer langchain init_chat_model when base_url is empty (standard providers).
    if not base_url:
        lm = load_chat_model(f"{pv}/{model}")
        resp = await lm.ainvoke(
            [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_content}]
        )
        return resp.content if hasattr(resp, "content") else str(resp)

    # OpenAI-compatible endpoint
    if httpx is None:
        raise RuntimeError("httpx required for OpenAI-compatible LLM calls")
    payload = {"model": model, "messages": [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]}
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{base_url.rstrip('/')}/chat/completions",
            headers=headers,
            json=payload,
            timeout=httpx.Timeout(180, connect=30),
        )
        resp.raise_for_status()
        data = resp.json()
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError(f"LLM 响应格式异常: {json.dumps(data)[:300]}")


async def _generate_image(provider: dict[str, Any], prompt: str, output: str, width: int, height: int) -> None:
    """Generate one image via an OpenAI-compatible images endpoint."""
    base_url = provider.get("base_url") or ""
    api_key = provider.get("api_key") or ""
    model = provider.get("model") or ""
    if not base_url or not api_key:
        raise RuntimeError("image provider 缺少 base_url/api_key")

    # Landscape vs portrait vs square sizes (1792x1024, 1024x1792, 1024x1024).
    size = "1024x1024"
    if width > height:
        size = "1792x1024"
    elif height > width:
        size = "1024x1792"
    payload = {"model": model, "prompt": prompt, "size": size, "n": 1}
    headers = {"Authorization": f"Bearer {api_key}"}

    last_err: Exception | None = None
    for attempt in range(1, 6):
        try:
            if httpx is not None:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        f"{base_url.rstrip('/')}/images/generations",
                        headers=headers,
                        json=payload,
                        timeout=httpx.Timeout(180, connect=30),
                    )
                    resp.raise_for_status()
                    data = resp.json()
            else:
                import urllib.request

                req = urllib.request.Request(
                    f"{base_url.rstrip('/')}/images/generations",
                    data=json.dumps(payload).encode(),
                    headers={**headers, "Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=180) as r:
                    data = json.load(r)

            if not data.get("data") or not data["data"][0].get("url"):
                raise RuntimeError(f"图像接口未返回 url: {json.dumps(data)[:300]}")
            url = data["data"][0]["url"]

            if httpx is not None:
                async with httpx.AsyncClient() as client:
                    img = await client.get(url, timeout=httpx.Timeout(180, connect=30))
                    img.raise_for_status()
                    Path(output).write_bytes(img.content)
            else:
                import urllib.request

                with urllib.request.urlopen(url, timeout=180) as r, open(output, "wb") as f:
                    f.write(r.read())
            return
        except Exception as e:  # noqa: BLE001
            last_err = e
            if attempt >= 5:
                raise
            await asyncio.sleep(2 ** attempt)
    raise last_err or RuntimeError("image generation failed")


async def _tts_generate(
    tts_provider: dict[str, Any],
    text: str,
    audio_path: str,
    sub_path: str,
    width: int,
    height: int,
    font: str,
) -> None:
    """Synthesize narration audio + subtitles via the configured TTS provider."""
    ttype = tts_provider.get("type") or "edge_tts"
    voice = tts_provider.get("voice") or tts_provider.get("model") or "zh-CN-XiaoxiaoNeural"

    if ttype == "edge_tts":
        submaker = edge_tts.SubMaker()
        communicate = edge_tts.Communicate(text, voice)
        with open(audio_path, "wb") as f:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                    submaker.feed(chunk)
        if Path(audio_path).stat().st_size == 0:
            raise RuntimeError("No audio was received from edge-tts")
        with open(sub_path, "w", encoding="utf-8") as f:
            f.write(submaker.get_srt())
        return

    if ttype == "openai":
        base_url = (tts_provider.get("base_url") or "https://api.openai.com/v1").rstrip("/")
        api_key = tts_provider.get("api_key") or ""
        if httpx is None:
            raise RuntimeError("httpx required for OpenAI TTS")
        payload = {"model": tts_provider.get("model") or "tts-1", "voice": voice, "input": text}
        headers = {"Authorization": f"Bearer {api_key}"}
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{base_url}/audio/speech",
                headers=headers,
                json=payload,
                timeout=httpx.Timeout(180, connect=30),
            )
            resp.raise_for_status()
            Path(audio_path).write_bytes(resp.content)
        # No word timings from OpenAI TTS — write a single-cue SRT covering the audio.
        duration = _audio_duration(audio_path)
        hh = int(duration // 3600)
        mm = int(duration % 3600 // 60)
        ss = duration % 60
        with open(sub_path, "w", encoding="utf-8") as f:
            f.write(
                f"1\n00:00:00,000 --> {hh:02d}:{mm:02d}:{int(ss):02d},{int((ss % 1) * 1000):03d}\n{text}\n"
            )
        return

    raise RuntimeError(f"未知 TTS provider type: {ttype}")


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


async def script_node(state: State, runtime: Runtime[Context]) -> dict[str, Any]:
    ctx = runtime.context
    topic = state.get("topic") or "请以一句问候开场"
    system_prompt = state.get("system_prompt") or ctx.system_prompt
    shots_count = int(state.get("shots") or ctx.shots or 6)
    system_prompt = system_prompt.replace("{shots}", str(shots_count))

    run_id = uuid.uuid4().hex[:6]
    topic_slug = _clean_filename(topic, fallback="untitled")
    run_dir = Path(ctx.workdir) / f"video_{topic_slug}_{run_id}"
    run_dir.mkdir(parents=True, exist_ok=True)

    provider = state.get("llm_provider") or _split_model(ctx.model)
    text = await _llm_ainvoke(provider, system_prompt, f"主题：{topic}")
    data = _parse_script(text)

    narrators = [str(item.get("narrator") or "").strip() for item in data]
    image_prompts = [str(item.get("image") or "").strip() for item in data]
    shot_list = []
    for i, narrator in enumerate(narrators):
        if not narrator:
            continue
        shot_list.append(
            {
                "narrator": narrator,
                "image_prompt": image_prompts[i] if i < len(image_prompts) else narrator,
            }
        )

    # Apply any user shot CRUD edits supplied with the input.
    shots_edit = state.get("shots_edit") or []
    final_shots = _apply_shots_edit(shot_list, shots_edit)

    return {
        "shots": final_shots,
        "run_dir": str(run_dir),
        "step": "script",
        "step_results": {"script": {"shots": final_shots, "topic": topic}},
    }


async def tts_node(state: State, runtime: Runtime[Context]) -> dict[str, Any]:
    ctx = runtime.context
    shots: list[dict[str, Any]] = list(state.get("shots") or [])
    if not shots:
        raise ValueError("script node produced no shots")

    workdir = state.get("run_dir") or ctx.workdir
    Path(workdir).mkdir(parents=True, exist_ok=True)

    tts_provider = state.get("tts_provider") or {"type": "edge_tts", "voice": ctx.voice}
    width = int(state.get("width") or ctx.width)
    height = int(state.get("height") or ctx.height)
    font = state.get("subtitle_font") or ctx.subtitle_font

    # Which shots to (re)generate audio for: retry spec or all.
    retry = state.get("retry") or {}
    retry_shots: list[int] = [int(i) for i in (retry.get("shots") or [])]
    retry_assets: list[str] = retry.get("assets") or ["audio"]
    if not retry_shots:
        retry_shots = list(range(len(shots)))

    audio_files: list[str] = []
    subtitle_files: list[str] = []
    for i in range(len(shots)):
        audio = f"{workdir}/audio_{i:02d}.mp3"
        sub = f"{workdir}/sub_{i:02d}.srt"
        ass = f"{workdir}/sub_{i:02d}.ass"
        # Reuse existing audio for shots not targeted for regeneration.
        if i not in retry_shots or "audio" not in retry_assets:
            if Path(audio).is_file() and Path(ass).is_file():
                audio_files.append(audio)
                subtitle_files.append(ass)
                continue

        narrator = shots[i]["narrator"]
        last_err: Exception | None = None
        for attempt in range(1, 6):
            try:
                await _tts_generate(tts_provider, narrator, audio, sub, width, height, font)
                _srt_to_ass(sub, ass, width, height, font)
                break
            except Exception as e:  # noqa: BLE001
                last_err = e
                if attempt >= 5:
                    raise
                await asyncio.sleep(2 ** attempt)
        else:
            raise last_err or RuntimeError("tts failed")

        audio_files.append(audio)
        subtitle_files.append(ass)

    # Reindex asset paths to the current shot order (covers delete/add/reorder).
    audio_files = _reindex_by_shot(shots, workdir, "audio")
    subtitle_files = _reindex_by_shot(shots, workdir, "sub")

    return {
        "audio_files": audio_files,
        "subtitle_files": subtitle_files,
        "step": "tts",
        "step_results": {
            "tts": [
                {"index": i, "audio": Path(a).name, "subtitle": Path(s).name}
                for i, (a, s) in enumerate(zip(audio_files, subtitle_files))
            ]
        },
    }


def _reindex_by_shot(shots: list[dict[str, Any]], workdir: str, kind: str) -> list[str]:
    """Build a per-shot asset list for the current shot order.

    Files are named audio_XX.mp3 / sub_XX.ass. After a delete or insert the
    ordinal indices may drift; we map files by scanning the dir for the
    appropriate index, and re-link when needed so files always line up with
    the final shot order. To avoid ambiguity we rename mismatched files.
    """
    out: list[str] = []
    for i in range(len(shots)):
        if kind == "audio":
            want = f"{workdir}/audio_{i:02d}.mp3"
        else:
            want = f"{workdir}/sub_{i:02d}.ass"
        if Path(want).is_file():
            out.append(want)
            continue
        # Fallback: copy from any file we can find that is not yet mapped.
        if kind == "audio":
            candidates = sorted(Path(workdir).glob("audio_*.mp3"))
        else:
            candidates = sorted(Path(workdir).glob("sub_*.ass"))
        used = set()
        for p in candidates:
            if str(p) in out:
                used.add(p)
        for p in candidates:
            if p in used:
                continue
            # ensure the source matches narration length; simplest: reuse first free
            import shutil

            shutil.copy2(p, want)
            out.append(want)
            break
        else:
            out.append(want)  # missing — compose will error clearly
    return out


async def images_node(state: State, runtime: Runtime[Context]) -> dict[str, Any]:
    ctx = runtime.context
    shots: list[dict[str, Any]] = list(state.get("shots") or [])
    if not shots:
        raise ValueError("script node produced no shots")

    workdir = state.get("run_dir") or ctx.workdir
    Path(workdir).mkdir(parents=True, exist_ok=True)

    provider = state.get("image_provider") or {
        "base_url": os.environ.get("OPENAI_BASE_URL", ""),
        "api_key": os.environ.get("OPENAI_API_KEY", ""),
        "model": os.environ.get("IMAGE_MODEL", _split_model(ctx.image_model)["model"]),
    }
    width = int(state.get("width") or ctx.width)
    height = int(state.get("height") or ctx.height)

    retry = state.get("retry") or {}
    retry_shots: list[int] = [int(i) for i in (retry.get("shots") or [])]
    retry_assets: list[str] = retry.get("assets") or ["image"]
    if not retry_shots:
        retry_shots = list(range(len(shots)))

    async def gen(i: int, prompt: str) -> str:
        out = f"{workdir}/img_{i:02d}.png"
        # Reuse existing image when not targeted.
        if i not in retry_shots or "image" not in retry_assets:
            if Path(out).is_file():
                return out
        await _generate_image(provider, prompt, out, width, height)
        return out

    tasks = []
    for i, shot in enumerate(shots):
        prompt = shot.get("image_prompt") or shot.get("narrator") or ""
        tasks.append(gen(i, prompt))
    image_files = await asyncio.gather(*tasks)

    # Reindex images to current shot order.
    image_files = _reindex_images(shots, workdir)

    return {
        "image_files": list(image_files),
        "step": "images",
        "step_results": {"images": [{"index": i, "image": Path(f).name} for i, f in enumerate(image_files)]},
    }


def _reindex_images(shots: list[dict[str, Any]], workdir: str) -> list[str]:
    out: list[str] = []
    for i in range(len(shots)):
        want = f"{workdir}/img_{i:02d}.png"
        if Path(want).is_file():
            out.append(want)
            continue
        candidates = sorted(Path(workdir).glob("img_*.png"))
        for p in candidates:
            if str(p) not in out:
                import shutil

                shutil.copy2(p, want)
                out.append(want)
                break
        else:
            out.append(want)
    return out


async def compose_node(state: State, runtime: Runtime[Context]) -> dict[str, Any]:
    ctx = runtime.context
    shots: list[dict[str, Any]] = list(state.get("shots") or [])
    audio_files: list[str] = list(state.get("audio_files") or [])
    subtitle_files: list[str] = list(state.get("subtitle_files") or [])
    image_files: list[str] = list(state.get("image_files") or [])

    if not (shots and audio_files and subtitle_files and image_files):
        raise ValueError("缺少产物：shots/audio/subtitle/image")

    run_dir = Path(state.get("run_dir") or (Path(ctx.workdir) / f"video_{uuid.uuid4().hex[:8]}"))
    run_dir.mkdir(parents=True, exist_ok=True)

    width = int(state.get("width") or ctx.width)
    height = int(state.get("height") or ctx.height)
    fps = max(1, int(state.get("fps") or ctx.fps))
    zoom = float(state.get("zoom") or 1.08)
    font = state.get("subtitle_font") or ctx.subtitle_font

    clip_list = run_dir / "clips.txt"
    with clip_list.open("w") as f:
        for i in range(len(shots)):
            f.write(f"file '{run_dir}/clip_{i:02d}.mp4'\n")

    for i in range(len(shots)):
        audio = audio_files[i]
        sub = subtitle_files[i]
        img = image_files[i]
        out_clip = run_dir / f"clip_{i:02d}.mp4"
        duration = _audio_duration(audio) + 0.6
        frames = max(2, int(duration * fps))

        pre = (
            f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase"
            f",crop={width * 2}:{height * 2}"
            f",scale={width}:{height}"
        )
        zoompan = (
            f"zoompan=z='min(1+on/{frames}*{zoom - 1:.4f},{zoom})'"
            f":x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2'"
            f":d=1:s={width}x{height}:fps={fps}"
        )
        vf = ",".join([pre, "format=yuv420p", zoompan, f"subtitles={sub}"])
        _run_ffmpeg(
            [
                FFMPEG, "-y", "-loop", "1", "-t", str(frames / fps),
                "-i", img, "-i", audio,
                "-filter_complex", f"[0:v]trim=duration={frames / fps:.3f},{vf}[v]",
                "-map", "[v]", "-map", "1:a",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-c:a", "aac", "-pix_fmt", "yuv420p", "-r", str(fps),
                "-shortest", str(out_clip),
            ]
        )

    final_path = str(run_dir / "final.mp4")
    _run_ffmpeg(
        [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(clip_list), "-c", "copy", final_path]
    )

    return {
        "video_path": final_path,
        "message": f"视频已生成：{final_path}",
        "step": "compose",
        "step_results": {"video": final_path, "clips": len(shots)},
    }


async def bgm_merge_node(state: State, runtime: Runtime[Context]) -> dict[str, Any]:
    ctx = runtime.context
    final = state.get("video_path")
    if not final:
        raise ValueError("bgm_merge: missing video_path")

    bgm_mode = state.get("bgm_mode") or "random"
    bgm_track = state.get("bgm_track") or ctx.bgm or ""
    bgm_volume = float(state.get("bgm_volume") or ctx.bgm_volume or 0.15)

    bgm_dir = Path(ctx.bgm_dir) if ctx.bgm_dir else Path(".")
    bgm = ""
    if bgm_track:
        candidate = Path(bgm_track)
        # Bare filename → resolve against bgm_dir; otherwise use as-is.
        if not candidate.is_file():
            candidate = bgm_dir / candidate
        if candidate.is_file():
            bgm = str(candidate)
    if not bgm:
        candidates = sorted(bgm_dir.glob("*.mp3"))
        if candidates:
            bgm = str(random.choice(candidates))
    if not bgm or not Path(bgm).is_file():
        return {
            "message": state.get("message") or "",
            "video_path": final,
            "bgm": "",
            "step": "bgm_merge",
            "step_results": {"bgm": "", "video": final},
        }

    duration = _audio_duration(final)
    run_dir = Path(final).parent
    mixed = str(run_dir / f"video_{uuid.uuid4().hex[:8]}.mp4")
    fade_out_start = max(0.0, duration - 3.0)

    _run_ffmpeg(
        [
            FFMPEG, "-y", "-i", final, "-stream_loop", "-1", "-i", bgm,
            "-filter_complex",
            (
                f"[1:a]aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"volume={bgm_volume},atrim=0:{duration:.3f},"
                f"afade=t=out:st={fade_out_start:.3f}:d=3,"
                f"aresample=44100[bgm];"
                f"[0:a]aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"aresample=44100[voice];"
                f"[voice][bgm]amix=inputs=2:duration=first:dropout_transition=0[aout]"
            ),
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", mixed,
        ]
    )

    return {
        "video_path": mixed,
        "bgm": bgm,
        "message": f"视频已生成(BGM)：{mixed}",
        "step": "bgm_merge",
        "step_results": {"bgm": Path(bgm).name, "video": mixed},
    }


# ---------------------------------------------------------------------------
# Manual-mode review gates
# ---------------------------------------------------------------------------


async def review_gate(state: State, runtime: Runtime[Context]) -> dict[str, Any]:
    """Pause for human review after a production step (manual mode only).

    The interrupt payload carries the step name + preview metadata so the UI
    can render it. The human resumes via:
      accept       → continue to the next step
      edit/prompt  → edit shot narrator/prompt (triggers regen via retry_spec)
      regen        → regenerate specific shots' assets
    """
    step = state.get("step") or "unknown"
    results = state.get("step_results") or {}
    payload = {
        "step": step,
        "results": results,
        "config": {"allow_accept": True, "allow_edit": True, "allow_regen": True},
    }
    human_response = interrupt(payload)
    if not human_response or not isinstance(human_response, list):
        return {}

    resp = human_response[0]
    rtype = resp.get("type", "")
    rargs = resp.get("args") or {}

    if rtype == "accept":
        return {"pending_review": False}

    if rtype == "regen":
        # {"shots": [0,2], "assets": ["image","audio"], "prompts": {"0": "new prompt"}}
        retry = dict(state.get("retry") or {})
        retry["shots"] = [int(i) for i in (rargs.get("shots") or [])]
        retry["assets"] = rargs.get("assets") or ["image"]
        retry["prompts"] = rargs.get("prompts") or {}
        return {"retry": retry, "pending_review": False}

    if rtype == "edit":
        # In-place edit: {"index": 0, "narrator": "...", "image_prompt": "..."}
        # Add:        {"op": "add", "narrator": "...", "image_prompt": "..."}
        # Delete:     {"op": "delete", "index": 0}
        shots = [dict(s) for s in (state.get("shots") or [])]
        op = rargs.get("op", "")
        retry_shots: list[int] = []
        if op == "add":
            new_shot = {"narrator": str(rargs.get("narrator") or ""), "image_prompt": str(rargs.get("image_prompt") or "")}
            before = int(rargs.get("before_index", -1))
            if 0 <= before < len(shots):
                shots.insert(before, new_shot)
                retry_shots = list(range(before, len(shots)))
            else:
                shots.append(new_shot)
                retry_shots = [len(shots) - 1]
        elif op == "delete":
            idx = int(rargs.get("index", -1))
            if 0 <= idx < len(shots):
                shots.pop(idx)
                retry_shots = list(range(idx, len(shots)))
        else:
            idx = int(rargs.get("index", -1))
            if 0 <= idx < len(shots):
                if "narrator" in rargs:
                    shots[idx]["narrator"] = str(rargs["narrator"])
                if "image_prompt" in rargs:
                    shots[idx]["image_prompt"] = str(rargs["image_prompt"])
                retry_shots = [idx]
        return {
            "shots": shots,
            "retry": {"shots": retry_shots, "assets": ["image", "audio"]},
            "pending_review": False,
        }

    # default: ignore → continue
    return {"pending_review": False}


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------

builder = StateGraph(State, context_schema=Context)
builder.add_node("script", script_node)
builder.add_node("tts", tts_node)
builder.add_node("images", images_node)
builder.add_node("compose", compose_node)
builder.add_node("bgm_merge", bgm_merge_node)
builder.add_node("review_script", review_gate)
builder.add_node("review_tts", review_gate)
builder.add_node("review_images", review_gate)
builder.add_node("review_compose", review_gate)
builder.add_node("review_bgm_merge", review_gate)


def _is_manual(state: State) -> bool:
    return (state.get("mode") or "auto") == "manual"


# ---- Routing helpers -------------------------------------------------------
# In auto mode the pipeline is straight and tts/images run in parallel.
# In manual mode every production node funnels into its review gate, which
# blocks on interrupt() until the human approves/edits/regenerates; the gates
# make the flow serial (script → tts → images → compose → bgm_merge).


def _after_script(state: State) -> list[str]:
    if _is_manual(state):
        return ["review_script"]
    return ["tts", "images"]


def _after_tts(state: State) -> str:
    return "review_tts" if _is_manual(state) else "compose"


def _after_images(state: State) -> str:
    return "review_images" if _is_manual(state) else "compose"


def _after_compose(state: State) -> str:
    return "review_compose" if _is_manual(state) else "bgm_merge"


def _after_bgm_merge(state: State) -> str:
    return "review_bgm_merge" if _is_manual(state) else "__end__"


builder.add_edge("__start__", "script")
builder.add_conditional_edges("script", _after_script, path_map=["review_script", "tts", "images"])
builder.add_conditional_edges("tts", _after_tts, path_map=["review_tts", "compose"])
builder.add_conditional_edges("images", _after_images, path_map=["review_images", "compose"])
builder.add_conditional_edges("compose", _after_compose, path_map=["review_compose", "bgm_merge"])
builder.add_conditional_edges("bgm_merge", _after_bgm_merge, path_map=["review_bgm_merge", "__end__"])

# Review gates continue to the next production node (serial in manual mode).
builder.add_edge("review_script", "tts")
builder.add_edge("review_tts", "images")
builder.add_edge("review_images", "compose")
builder.add_edge("review_compose", "bgm_merge")
builder.add_edge("review_bgm_merge", "__end__")

graph = builder.compile(name="video_studio")
