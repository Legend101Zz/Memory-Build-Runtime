"""Task frame construction."""

from __future__ import annotations

from mbr.core.ids import new_id
from mbr.core.time import now_iso
from mbr.runtime.models import GoalStack, TaskFrame


def make_task_frame(intent: str, goal: str | None = None, scope_ids: list[str] | None = None) -> tuple[TaskFrame, GoalStack]:
    selected_goal = goal or intent
    return (
        TaskFrame(id=new_id("taskframe"), goal=selected_goal, intent=intent, scope_ids=scope_ids or [], opened_at=now_iso()),
        GoalStack(goals=[selected_goal]),
    )
