"""队伍报到领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。
跨模块联动：确认报到后自动更新参赛队伍的签到状态。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class TeamCheckinService(BaseModuleService):
    MODULE = "team_checkin"
    ENTITY = "报到单"
    OPERATION_TERM = "确认报到"
    LIST_FIELDS = ["队伍名称", "报到日期", "报到人员", "人数核对", "住宿安排", "餐饮需求", "报到状态", "备注说明"]
    REQUIRED_FIELDS = ["队伍名称", "报到日期", "报到人员"]
    STATUS_ORDER = ["草稿", "待确认", "已报到", "已退房"]
    ACTION_RULES = {"确认报到": "已报到", "调整住宿": "待确认", "办理退房": "已退房"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        if entry is None:
            return entry, message
        # 跨模块联动：确认报到 → 更新参赛队伍审核状态
        if action == "确认报到":
            from app.services.cross_module import on_team_checkin_confirmed
            cross_logs = on_team_checkin_confirmed(entry)
            if cross_logs:
                message += " | " + "；".join(cross_logs)
        return entry, message
