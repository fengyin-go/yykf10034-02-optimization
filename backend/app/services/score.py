"""成绩登记领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。
跨模块联动：确认成绩后自动重新计算排名统计的总积分。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class ScoreService(BaseModuleService):
    MODULE = "score"
    ENTITY = "成绩单"
    OPERATION_TERM = "确认成绩"
    LIST_FIELDS = ["关联赛程", "队伍名称", "得分项", "得分值", "登记时间", "登记人员", "确认状态", "备注说明"]
    REQUIRED_FIELDS = ["关联赛程", "队伍名称", "得分项"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已争议"]
    ACTION_RULES = {"确认成绩": "已确认", "修正成绩": "待确认", "发起争议": "已争议"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        if entry is None:
            return entry, message
        # 跨模块联动：确认成绩 → 重新计算排名总积分
        if action == "确认成绩":
            from app.services.cross_module import on_score_confirmed
            cross_logs = on_score_confirmed(entry)
            if cross_logs:
                message += " | " + "；".join(cross_logs)
        return entry, message
