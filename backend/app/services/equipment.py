"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EquipmentService(BaseModuleService):
    MODULE = "equipment"
    ENTITY = "器材"
    OPERATION_TERM = "领用器材"
    LIST_FIELDS = ["器材名称", "规格型号", "持用数量", "出借数量", "归还状态", "损坏情况", "上次盘点", "备注说明"]
    REQUIRED_FIELDS = ["器材名称", "规格型号", "持用数量"]
    STATUS_ORDER = ["草稿", "可用", "已领用", "已归还"]
    ACTION_RULES = {"领用器材": "已领用", "报损器材": "可用", "确认归还": "已归还"}
    NEGATIVE_ACTIONS = []
