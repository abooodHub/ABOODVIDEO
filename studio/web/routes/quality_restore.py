"""Local-only preview and explicit start for quality restoration."""
import uuid
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from studio.core.picker import select_folder
from studio.core.quality_restore import catalog, scan, runner

router = APIRouter(prefix="/api/quality-restore")
previews = {}


class Mapping(BaseModel):
    group: str = Field(max_length=1000)
    video_id: UUID
    qualities: list[Literal["360p", "480p", "720p", "1080p", "1440p", "2160p"]] = Field(min_length=1, max_length=6)


class Start(BaseModel):
    preview: UUID
    series: str = Field(min_length=1, max_length=150)
    mappings: list[Mapping] = Field(min_length=1, max_length=5000)
    confirmed: bool = False


@router.get("/catalog")
async def get_catalog(name: str | None = None):
    try:
        return await run_in_threadpool(catalog, name)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, "تعذر الاتصال بالمنصة") from exc


@router.post("/scan")
async def choose_folder():
    path = await run_in_threadpool(select_folder, title="اختر مجلد الجودات المحوّلة للاستعادة")
    if not path:
        return {"cancelled": True}
    try:
        groups = await run_in_threadpool(scan, path)
    except (OSError, UnicodeError, ValueError) as exc:
        raise HTTPException(400, "تعذر قراءة مجلد الجودات") from exc
    token = str(uuid.uuid4())
    previews.clear()
    previews[token] = groups
    return {"preview": token, "groups": [{"group": group, "qualities": list(parts)} for group, parts in groups.items()]}


@router.post("/start")
async def start(payload: Start):
    if not payload.confirmed:
        raise HTTPException(400, "أكد مطابقة الملفات للحلقات")
    groups = previews.get(str(payload.preview))
    if groups is None:
        raise HTTPException(409, "أعد اختيار المجلد")
    try:
        episodes = (await run_in_threadpool(catalog, payload.series))["episodes"]
        allowed = {e["id"]: set(e["missing"]) for e in episodes}
        tasks, seen = [], set()
        for item in payload.mappings:
            parts = groups.get(item.group, {})
            for quality in item.qualities:
                key = (str(item.video_id), quality)
                if key in seen or quality not in parts or key[0] not in allowed:
                    raise ValueError("مطابقة مكررة أو حلقة غير متاحة")
                seen.add(key)
                if quality in allowed[key[0]]:
                    tasks.append((key[0], quality, parts[quality]))
        if not tasks:
            raise ValueError("لا توجد جودات محذوفة ضمن المطابقة")
        runner.start(tasks)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, "تعذر بدء الاستعادة") from exc
    return {"ok": True}


@router.get("/status")
async def status():
    return runner.snapshot()


@router.post("/resume")
async def resume():
    try:
        await run_in_threadpool(runner.resume)
    except (ValueError, OSError) as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, "تعذر استئناف الاستعادة") from exc
    return {"ok": True}


@router.post("/stop")
async def stop():
    runner.cancel.set()
    return {"ok": True}
