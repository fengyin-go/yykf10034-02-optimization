"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MedicalService(BaseModuleService):
    MODULE = "medical"
    ENTITY = "医疗记录"
    OPERATION_TERM = "审核记录"
    LIST_FIELDS = ["患者姓名", "所属队伍", "伤病类型", "处理时间", "处理措施", "医护人员", "是否送院", "备注说明"]
    REQUIRED_FIELDS = ["患者姓名", "所属队伍", "伤病类型"]
    STATUS_ORDER = ["草稿", "待审核", "已处理", "已归档"]
    ACTION_RULES = {"审核记录": "已处理", "补充信息": "草稿", "归档记录": "已归档"}
    NEGATIVE_ACTIONS = []
