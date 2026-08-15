"""Client for the Aegra (Agent Protocol) server.

Wraps the HTTP API for thread creation, run submission, state polling, and
resuming interrupted runs via Command resume.
"""

from __future__ import annotations

import httpx
from typing import Any

from app.config import AEGRA_URL


class AegraClient:
    def __init__(self, base_url: str = AEGRA_URL) -> None:
        self.base_url = base_url.rstrip("/")

    async def _req(self, method: str, path: str, **kwargs: Any) -> Any:
        async with httpx.AsyncClient(timeout=httpx.Timeout(300, connect=30)) as client:
            resp = await client.request(method, f"{self.base_url}{path}", **kwargs)
            if resp.status_code >= 400:
                raise RuntimeError(f"Aegra {method} {path} -> {resp.status_code}: {resp.text[:300]}")
            if not resp.content:
                return None
            try:
                return resp.json()
            except Exception:
                return resp.text

    async def create_thread(self, thread_id: str, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"thread_id": thread_id, "ifExists": "do_nothing"}
        if metadata:
            payload["metadata"] = metadata
        return await self._req("POST", "/threads", json=payload)

    async def get_thread(self, thread_id: str) -> dict[str, Any]:
        return await self._req("GET", f"/threads/{thread_id}")

    async def start_run(
        self,
        thread_id: str,
        assistant_id: str,
        input_data: dict[str, Any],
        stream: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "assistant_id": assistant_id,
            "input": input_data,
            "stream": stream,
        }
        return await self._req("POST", f"/threads/{thread_id}/runs/wait", json=payload)

    async def resume_run(
        self,
        thread_id: str,
        assistant_id: str,
        command: dict[str, Any],
        stream: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "assistant_id": assistant_id,
            "command": command,
            "stream": stream,
        }
        return await self._req("POST", f"/threads/{thread_id}/runs/wait", json=payload)

    async def get_thread_state(self, thread_id: str) -> dict[str, Any]:
        return await self._req("GET", f"/threads/{thread_id}/state")

    async def list_assistants(self) -> list[dict[str, Any]]:
        data = await self._req("GET", "/assistants")
        if isinstance(data, dict):
            return data.get("assistants", [])
        return data or []


aegra_client = AegraClient()
