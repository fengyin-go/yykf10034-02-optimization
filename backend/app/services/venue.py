"""场地管理领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。
跨模块联动：预定场地后自动检查赛程编排的场地冲突。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class VenueService(BaseModuleService):
    MODULE = "venue"
    ENTITY = "场地"
    OPERATION_TERM = "预定场地"
    LIST_FIELDS = ["场地名称", "场地类型", "容纳人数", "场地位置", "当前状态", "预定日期", "维护情况", "备注说明"]
    REQUIRED_FIELDS = ["场地名称", "场地类型", "容纳人数"]
    STATUS_ORDER = ["草稿", "可用", "已预定", "维护中"]
    ACTION_RULES = {"预定场地": "已预定", "取消预定": "可用", "报修维护": "维护中"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        if entry is None:
            return entry, message
        # 跨模块联动：预定场地 → 检查赛程场地冲突
        if action == "预定场地":
            from app.services.cross_module import on_venue_booked
            cross_logs = on_venue_booked(entry)
            if cross_logs:
                message += " | " + "；".join(cross_logs)
        return entry, message
