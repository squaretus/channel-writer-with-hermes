from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from app.config import settings
from app.schemas.skill_inventory import SkillInventoryOut
from app.services.skill_inventory import scan_skill_inventory

router = APIRouter(prefix="/admin/skills", tags=["skills"])


@router.get("", response_model=list[SkillInventoryOut])
async def skills_list(instance: str = Query("personal")):
    if instance not in {"personal", "editorial"}:
        raise HTTPException(status_code=422, detail="instance должен быть personal или editorial")
    state_db = settings.hermes_paths(instance).state_db
    if not state_db:
        return []
    local_root = Path(state_db).parent / "skills"
    repo_root = (
        Path(settings.hermes_repo_skills_dir)
        if settings.hermes_repo_skills_dir
        else None
    )
    return scan_skill_inventory(
        instance=instance, local_root=local_root, repo_root=repo_root
    )
