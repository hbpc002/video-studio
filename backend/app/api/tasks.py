"""Task API routes."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Task
from app.schemas import (
    AddShotRequest,
    ApproveRequest,
    DeleteShotRequest,
    EditShotRequest,
    RegenRequest,
    RejectRequest,
    TaskCreate,
    TaskDetail,
    TaskView,
)
from app.services import tasks as task_service

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def _get_task(db: Session, task_id: int) -> Task:
    t = db.get(Task, task_id)
    if not t:
        raise HTTPException(404, "task not found")
    return t


@router.post("", response_model=TaskView)
async def create_task(payload: TaskCreate, db: Session = Depends(get_db)) -> Task:
    task = Task(topic=payload.topic, mode=payload.mode)
    db.add(task)
    db.commit()
    db.refresh(task)
    # Submit in the background so the HTTP call returns immediately.
    asyncio.create_task(task_service.submit_task(task.id, payload.model_dump()))
    return task


@router.get("", response_model=list[TaskView])
def list_tasks(db: Session = Depends(get_db)) -> list[Task]:
    return db.query(Task).order_by(Task.id.desc()).limit(100).all()


@router.get("/{task_id}", response_model=TaskDetail)
def get_task(task_id: int, db: Session = Depends(get_db)) -> Task:
    return _get_task(db, task_id)


@router.post("/{task_id}/approve", response_model=TaskView)
async def approve_step(task_id: int, payload: ApproveRequest, db: Session = Depends(get_db)) -> Task:
    task = _get_task(db, task_id)
    if task.status != "awaiting_review":
        raise HTTPException(409, f"task not awaiting review (status={task.status})")
    await task_service.human_action(db, task, "accept", {})
    return task


@router.post("/{task_id}/regen", response_model=TaskView)
async def regen_shots(task_id: int, payload: RegenRequest, db: Session = Depends(get_db)) -> Task:
    task = _get_task(db, task_id)
    if task.status != "awaiting_review":
        raise HTTPException(409, f"task not awaiting review (status={task.status})")
    await task_service.human_action(
        db,
        task,
        "regen",
        {"shots": payload.shots, "assets": payload.assets, "prompts": payload.prompts},
    )
    return task


@router.post("/{task_id}/edit-shot", response_model=TaskView)
async def edit_shot(task_id: int, payload: EditShotRequest, db: Session = Depends(get_db)) -> Task:
    task = _get_task(db, task_id)
    if task.status != "awaiting_review":
        raise HTTPException(409, f"task not awaiting review (status={task.status})")
    await task_service.human_action(
        db,
        task,
        "edit",
        {"index": payload.index, "narrator": payload.narrator, "image_prompt": payload.image_prompt},
    )
    return task


@router.post("/{task_id}/add-shot", response_model=TaskView)
async def add_shot(task_id: int, payload: AddShotRequest, db: Session = Depends(get_db)) -> Task:
    task = _get_task(db, task_id)
    if task.status != "awaiting_review":
        raise HTTPException(409, f"task not awaiting review (status={task.status})")
    await task_service.human_action(
        db,
        task,
        "edit",
        {"op": "add", "narrator": payload.narrator, "image_prompt": payload.image_prompt},
    )
    return task


@router.post("/{task_id}/delete-shot", response_model=TaskView)
async def delete_shot(task_id: int, payload: DeleteShotRequest, db: Session = Depends(get_db)) -> Task:
    task = _get_task(db, task_id)
    if task.status != "awaiting_review":
        raise HTTPException(409, f"task not awaiting review (status={task.status})")
    await task_service.human_action(db, task, "edit", {"op": "delete", "index": payload.index})
    return task


@router.post("/{task_id}/reject", response_model=TaskView)
async def reject_step(task_id: int, payload: RejectRequest, db: Session = Depends(get_db)) -> Task:
    task = _get_task(db, task_id)
    if task.status != "awaiting_review":
        raise HTTPException(409, f"task not awaiting review (status={task.status})")
    await task_service.human_action(db, task, "response", payload.reason)
    return task


@router.post("/{task_id}/draft-shot")
async def draft_shot(task_id: int, db: Session = Depends(get_db)) -> dict:
    task = _get_task(db, task_id)
    result = await task_service.ai_draft_shot(db, task, task.topic, len(task.shots))
    return result
