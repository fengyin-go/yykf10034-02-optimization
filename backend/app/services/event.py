"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EventService(BaseModuleService):
    MODULE = "event"
    ENTITY = "赛事"
    OPERATION_TERM = "确认开赛"
    LIST_FIELDS = ["赛事名称", "赛事类型", "主办单位", "开始日期", "结束日期", "参赛规模", "赛事状态", "备注说明"]
    REQUIRED_FIELDS = ["赛事名称", "赛事类型", "主办单位"]
    STATUS_ORDER = ["草稿", "待确认", "进行中", "已闭幕"]
    ACTION_RULES = {"确认开赛": "进行中", "调整赛程": "待确认", "闭幕归档": "已闭幕"}
    NEGATIVE_ACTIONS = []
