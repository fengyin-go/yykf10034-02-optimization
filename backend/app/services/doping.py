"""兴奋剂检测领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。
跨模块联动：检测结果异常时自动冻结排名统计。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class DopingService(BaseModuleService):
    MODULE = "doping"
    ENTITY = "检测单"
    OPERATION_TERM = "审核结果"
    LIST_FIELDS = ["受检队伍", "受检人员", "检测项目", "样本编号", "检测日期", "检测结果", "复查状态", "备注说明"]
    REQUIRED_FIELDS = ["受检队伍", "受检人员", "检测项目"]
    STATUS_ORDER = ["草稿", "待审核", "已公布", "正在复查"]
    ACTION_RULES = {"审核结果": "已公布", "发起复查": "待审核", "公布结果": "正在复查"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        if entry is None:
            return entry, message
        # 跨模块联动：检测结果异常 → 冻结排名统计
        if action == "审核结果":
            from app.services.cross_module import on_doping_abnormal
            cross_logs = on_doping_abnormal(entry)
            if cross_logs:
                message += " | " + "；".join(cross_logs)
        return entry, message
