"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CeremonyService(BaseModuleService):
    MODULE = "ceremony"
    ENTITY = "仪式单"
    OPERATION_TERM = "确认仪式"
    LIST_FIELDS = ["仪式类型", "举办日期", "举办场地", "参与人员", "节目流程", "物资清单", "彩排时间", "备注说明"]
    REQUIRED_FIELDS = ["仪式类型", "举办日期", "举办场地"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已完成"]
    ACTION_RULES = {"确认仪式": "已确认", "调整流程": "待确认", "完成仪式": "已完成"}
    NEGATIVE_ACTIONS = []
