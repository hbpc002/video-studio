"""Task orchestration: talk to Aegra, track state, resume on human input.

Lifecycle of a task:
  queued → running → (manual mode) awaiting_review ──> running ──> completed
                                   │ (approve/accept)
                                   └─> running
  running → failed (on exception)
"""

from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import AEGRA_URL
from app.models import Approval, Provider, Shot, Task, Template
from app.security import decrypt_secret
from app.services.aegra_client import aegra_client

logger = logging.getLogger(__name__)

VIDEO_AGENT_GRAPH = "video_studio"

# In-memory watchlist of running tasks -> background poller resumes them.
_loop: asyncio.AbstractEventLoop | None = None
_watchlist: set[int] = set()
_lock = threading.Lock()


async def _assistant_id(db: Session) -> str:
    """Find the assistant id for the video_studio graph."""
    try:
        assistants = await aegra_client.list_assistants()
    except Exception:
        return ""
    for a in assistants:
        if a.get("graph_id") == VIDEO_AGENT_GRAPH:
            return a["assistant_id"]
    return ""


def _provider_dict(db: Session, provider_id: int | None, ptype: str) -> dict:
    if provider_id:
        p = db.get(Provider, provider_id)
        if p and p.ptype == ptype:
            return {
                "provider": p.provider,
                "model": p.model,
                "base_url": p.base_url,
                "api_key": decrypt_secret(p.api_key_enc),
                "type": "edge_tts" if ptype == "tts" and p.provider == "edge_tts" else p.provider,
                "voice": p.model if ptype == "tts" else "",
            }
    return {}


def build_run_input(db: Session, task: Task, create_payload: dict) -> dict:
    """Construct the graph input dict from a task + creation payload.

    Template config wins unless the payload explicitly overrides a canvas
    value (schema defaults like width=1920 must not shadow the template).
    """
    template_cfg: dict = {}
    if create_payload.get("template_id"):
        t = db.get(Template, create_payload["template_id"])
        if t:
            template_cfg = dict(t.config or {})

    def _pick(key: str, fallback):
        # Payload value (explicit user override) beats template; absent (None) → template or built-in default.
        v = create_payload.get(key)
        if v is not None and v != "":
            return v
        return template_cfg.get(key, fallback)

    width = int(_pick("width", 1920))
    height = int(_pick("height", 1080))
    fps = int(_pick("fps", 30))
    zoom = float(_pick("zoom", 1.08))
    shots = int(_pick("shots", 6))
    voice = _pick("voice", "zh-CN-XiaoxiaoNeural")

    inp: dict = {
        "topic": task.topic,
        "shots": shots,
        "mode": task.mode,
        "width": width,
        "height": height,
        "fps": fps,
        "zoom": zoom,
        "voice": voice,
        "bgm_mode": create_payload.get("bgm_mode", "random"),
        "bgm_track": create_payload.get("bgm_track", ""),
        "bgm_volume": float(create_payload.get("bgm_volume", 0.15)),
    }

    llm = _provider_dict(db, create_payload.get("llm_provider_id"), "llm")
    if llm:
        inp["llm_provider"] = llm
    img = _provider_dict(db, create_payload.get("image_provider_id"), "image")
    if img:
        inp["image_provider"] = img
    tts = _provider_dict(db, create_payload.get("tts_provider_id"), "tts")
    if tts:
        inp["tts_provider"] = tts

    return inp


async def submit_task(task_id: int, create_payload: dict) -> None:
    """Create a thread on Aegra and start the run.

    Opens its own DB session because this runs as a background task after the
    request-scoped session has been closed.
    """
    from app.database import SessionLocal

    with SessionLocal() as db:
        task = db.get(Task, task_id)
        if not task:
            logger.error("submit_task: task %s not found", task_id)
            return
        assistant_id = await _assistant_id(db)
        if not assistant_id:
            task.status = "failed"
            task.error = f"找不到 graph '{VIDEO_AGENT_GRAPH}' 的 assistant，请确认已在 aegra.json 注册"
            db.commit()
            return

        task.assistant_id = assistant_id
        thread_id = f"vs_{uuid.uuid4().hex[:16]}"
        task.thread_id = thread_id

        # Persist initial shots placeholder so UI has something to render.
        db.commit()

        await aegra_client.create_thread(thread_id, metadata={"task_id": str(task_id), "topic": task.topic})

        inp = build_run_input(db, task, create_payload)
        task.status = "running"
        task.current_step = "script"
        db.commit()

        try:
            # Fire the run. For manual mode the run pauses at the first review gate;
            # /runs/wait returns when the run stops (interrupt or completion).
            await aegra_client.start_run(thread_id, assistant_id, inp)
            # The call returning means either completed or interrupted. Poller will
            # reconcile actual status; mark running for now.
        except Exception as e:
            logger.exception("run failed")
            task.status = "failed"
            task.error = str(e)
            db.commit()
            return

        _watch(task_id)


def _watch(task_id: int) -> None:
    with _lock:
        _watchlist.add(task_id)


def unwatch(task_id: int) -> None:
    with _lock:
        _watchlist.discard(task_id)


async def reconcile_task(db: Session, task: Task) -> None:
    """Check Aegra thread state and update the task accordingly."""
    if not task.thread_id:
        return
    try:
        state = await aegra_client.get_thread_state(task.thread_id)
    except Exception as e:
        logger.warning("state poll failed for task %s: %s", task.id, e)
        return

    status = (state or {}).get("status") or (state or {}).get("thread_status") or ""
    interrupts = (state or {}).get("interrupts") or []
    values = (state or {}).get("values") or {}

    if interrupts:
        # Awaiting human review.
        payload = interrupts[0]
        payload_inner = payload.get("value") or payload.get("payload") or {}
        step = payload_inner.get("step") or task.current_step or "script"
        task.status = "awaiting_review"
        task.current_step = step
        _sync_shots(db, task, values)
        db.commit()
        return

    if status in ("error", "failed"):
        task.status = "failed"
        task.error = str(values.get("error", "") or "run error")
        db.commit()
        return

    if status in ("success", "completed") or task.status == "running" and not interrupts:
        # Check for terminal values (video_path).
        video_path = values.get("video_path") or (values.get("step_results") or {}).get("video", "") if values else ""
        if isinstance(values, dict):
            step_results = values.get("step_results") or {}
            if isinstance(step_results, dict):
                video_path = step_results.get("video", "") or values.get("video_path", "")
            run_dir = values.get("run_dir", "")
            if run_dir:
                task.run_dir = run_dir
        if video_path:
            task.video_path = video_path
            task.status = "completed"
            _sync_shots(db, task, values)
        db.commit()
        return

    # Still running.
    if task.status != "awaiting_review":
        task.status = "running"
    _sync_shots(db, task, values)
    db.commit()


def _sync_shots(db: Session, task: Task, values: dict) -> None:
    """Persist the current shot list from graph state into the DB."""
    shots = values.get("shots") or []
    image_files = values.get("image_files") or []
    audio_files = values.get("audio_files") or []
    existing = {s.index: s for s in task.shots}
    rows_to_keep: list[Shot] = []
    for i, s in enumerate(shots):
        if not isinstance(s, dict):
            continue
        if i in existing:
            row = existing[i]
        else:
            row = Shot(task_id=task.id, index=i)
            db.add(row)
        row.narrator = s.get("narrator", row.narrator)
        row.image_prompt = s.get("image_prompt", row.image_prompt)
        row.image_file = image_files[i] if i < len(image_files) else row.image_file
        row.audio_file = audio_files[i] if i < len(audio_files) else row.audio_file
        row.image_ok = bool(row.image_file)
        row.audio_ok = bool(row.audio_file)
        rows_to_keep.append(row)
    # Remove stale rows that are no longer part of the graph shot list.
    for row in task.shots:
        if row not in rows_to_keep:
            db.delete(row)


# ---------------------------------------------------------------------------
# Background poller
# ---------------------------------------------------------------------------


async def poll_loop() -> None:
    """Periodically reconcile watched tasks."""
    from app.database import SessionLocal

    while True:
        try:
            with SessionLocal() as db:
                tasks = db.query(Task).filter(Task.status.in_(["running", "awaiting_review"])).all()
                for t in tasks:
                    await reconcile_task(db, t)
        except Exception:
            logger.exception("poll loop error")
        await asyncio.sleep(3)


# ---------------------------------------------------------------------------
# Human-in-the-loop actions
# ---------------------------------------------------------------------------


def _resume_command(action: str, args: dict) -> dict:
    """Build the Aegra resume Command for a review_gate response."""
    return {"resume": [{"type": action, "args": args}]}


async def human_action(db: Session, task: Task, action: str, args: dict) -> None:
    """Dispatch a human review action to the running (interrupted) task."""
    if not task.thread_id or not task.assistant_id:
        raise ValueError("task has no active thread")

    await aegra_client.resume_run(
        task.thread_id,
        task.assistant_id,
        _resume_command(action, args),
    )
    task.status = "running"
    db.add(
        Approval(
            task_id=task.id,
            step=task.current_step or "",
            action=action,
            detail=str(args)[:1000],
        )
    )
    db.commit()
    _watch(task.id)


# ---------------------------------------------------------------------------
# Shot draft helper (AI-written new shot)
# ---------------------------------------------------------------------------


async def ai_draft_shot(db: Session, task: Task, topic: str, index: int) -> dict:
    """Ask the configured LLM to draft one additional shot."""
    from video_studio import prompts as vs_prompts
    from video_studio.graph import _llm_ainvoke

    existing = "\n".join(
        f"{i}. {s.narrator}" for i, s in enumerate(sorted(task.shots, key=lambda x: x.index))
    )
    system = vs_prompts.SHOT_DRAFT_PROMPT.format(
        topic=topic, index=index, existing_shots=existing or "(empty)"
    )
    llm = _provider_dict(db, None, "llm")
    text = await _llm_ainvoke(llm or {"provider": "openai"}, system, f"主题：{topic}")
    import json as _json

    try:
        data = _json.loads(text.strip())
    except Exception:
        data = {"narrator": text.strip(), "image": ""}
    return {"narrator": data.get("narrator", ""), "image_prompt": data.get("image", "")}
