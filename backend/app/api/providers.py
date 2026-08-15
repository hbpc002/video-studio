"""Provider API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Provider
from app.schemas import ProviderCreate, ProviderUpdate, ProviderView
from app.security import encrypt_secret

router = APIRouter(prefix="/api/providers", tags=["providers"])


def _mask(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return key[:4] + "****" + key[-4:]


def _to_view(p: Provider) -> ProviderView:
    return ProviderView(
        id=p.id,
        ptype=p.ptype,
        name=p.name,
        provider=p.provider,
        model=p.model,
        base_url=p.base_url,
        api_key_masked=_mask(p.api_key_enc),
        is_builtin=p.is_builtin,
        enabled=p.enabled,
    )


@router.get("", response_model=list[ProviderView])
def list_providers(db: Session = Depends(get_db)) -> list[ProviderView]:
    return [_to_view(p) for p in db.query(Provider).order_by(Provider.ptype, Provider.id).all()]


@router.post("", response_model=ProviderView)
def create_provider(payload: ProviderCreate, db: Session = Depends(get_db)) -> ProviderView:
    p = Provider(
        ptype=payload.ptype,
        name=payload.name,
        provider=payload.provider,
        model=payload.model,
        base_url=payload.base_url,
        api_key_enc=encrypt_secret(payload.api_key),
        is_builtin=False,
        enabled=payload.enabled,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return _to_view(p)


@router.put("/{provider_id}", response_model=ProviderView)
def update_provider(provider_id: int, payload: ProviderUpdate, db: Session = Depends(get_db)) -> ProviderView:
    p = db.get(Provider, provider_id)
    if not p:
        raise HTTPException(404, "provider not found")
    data = payload.model_dump(exclude_unset=True)
    if "api_key" in data:
        if data["api_key"]:
            p.api_key_enc = encrypt_secret(data["api_key"])
        del data["api_key"]
    for field, val in data.items():
        if val is not None:
            setattr(p, field, val)
    db.commit()
    db.refresh(p)
    return _to_view(p)


@router.delete("/{provider_id}")
def delete_provider(provider_id: int, db: Session = Depends(get_db)) -> dict:
    p = db.get(Provider, provider_id)
    if not p:
        raise HTTPException(404, "provider not found")
    if p.is_builtin:
        raise HTTPException(400, "内置 provider 不可删除")
    db.delete(p)
    db.commit()
    return {"ok": True}
