"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SecurityService(BaseModuleService):
    MODULE = "security"
    ENTITY = "安保单"
    OPERATION_TERM = "确认安保"
    LIST_FIELDS = ["安保区域", "安保人员", "执勤时段", "突发事件", "处理结果", "上报时间", "交接确认", "备注说明"]
    REQUIRED_FIELDS = ["安保区域", "安保人员", "执勤时段"]
    STATUS_ORDER = ["草稿", "待确认", "已布防", "已撤防"]
    ACTION_RULES = {"确认安保": "已布防", "调整部署": "待确认", "撤防归档": "已撤防"}
    NEGATIVE_ACTIONS = []
