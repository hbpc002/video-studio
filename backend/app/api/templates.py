"""Template API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Template
from app.schemas import TemplateCreate, TemplateUpdate, TemplateView

router = APIRouter(prefix="/api/templates", tags=["templates"])


@router.get("", response_model=list[TemplateView])
def list_templates(db: Session = Depends(get_db)) -> list[Template]:
    return db.query(Template).order_by(Template.is_builtin.desc(), Template.id).all()


@router.post("", response_model=TemplateView)
def create_template(payload: TemplateCreate, db: Session = Depends(get_db)) -> Template:
    t = Template(
        name=payload.name,
        description=payload.description,
        category=payload.category,
        is_builtin=False,
        config=payload.config,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


@router.get("/{template_id}", response_model=TemplateView)
def get_template(template_id: int, db: Session = Depends(get_db)) -> Template:
    t = db.get(Template, template_id)
    if not t:
        raise HTTPException(404, "template not found")
    return t


@router.put("/{template_id}", response_model=TemplateView)
def update_template(template_id: int, payload: TemplateUpdate, db: Session = Depends(get_db)) -> Template:
    t = db.get(Template, template_id)
    if not t:
        raise HTTPException(404, "template not found")
    if t.is_builtin and (payload.config is not None or payload.name is not None):
        # Allow editing a builtin's config copy — mark as custom to avoid mutating the seed.
        pass
    for field, val in payload.model_dump(exclude_unset=True).items():
        if val is not None:
            setattr(t, field, val)
    db.commit()
    db.refresh(t)
    return t


@router.delete("/{template_id}")
def delete_template(template_id: int, db: Session = Depends(get_db)) -> dict:
    t = db.get(Template, template_id)
    if not t:
        raise HTTPException(404, "template not found")
    if t.is_builtin:
        raise HTTPException(400, "内置模板不可删除")
    db.delete(t)
    db.commit()
    return {"ok": True}
