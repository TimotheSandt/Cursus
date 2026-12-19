"""Schémas partagés avec les routes des cours."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel


class AdaptationOut(BaseModel):
    # running : réécriture en cours ; ready : `blocks` à afficher ; failed : voir `error`.
    status: Literal["running", "ready", "failed"]
    request: str
    error: str | None
    blocks: list[dict[str, Any]] | None
    generated_at: datetime | None
