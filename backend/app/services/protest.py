"""争议申诉领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。
跨模块联动：
  - 受理申诉后自动冻结关联成绩单的确认状态
  - 裁决改判后自动修正成绩单和排名统计
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class ProtestService(BaseModuleService):
    MODULE = "protest"
    ENTITY = "申诉单"
    OPERATION_TERM = "受理申诉"
    LIST_FIELDS = ["申诉队伍", "关联赛程", "申诉理由", "申诉时间", "受理裁判", "裁决结果", "裁决时间", "备注说明"]
    REQUIRED_FIELDS = ["申诉队伍", "关联赛程", "申诉理由"]
    STATUS_ORDER = ["草稿", "待受理", "受理中", "已裁决"]
    ACTION_RULES = {"受理申诉": "受理中", "调查取证": "待受理", "宣布裁决": "已裁决"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        if entry is None:
            return entry, message
        # 跨模块联动：受理申诉 → 冻结关联成绩单
        if action == "受理申诉":
            from app.services.cross_module import on_protest_accepted
            cross_logs = on_protest_accepted(entry)
            if cross_logs:
                message += " | " + "；".join(cross_logs)
        # 跨模块联动：宣布裁决 → 修正成绩单和排名
        if action == "宣布裁决":
            from app.services.cross_module import on_protest_verdict_changed
            cross_logs = on_protest_verdict_changed(entry)
            if cross_logs:
                message += " | " + "；".join(cross_logs)
        return entry, message
