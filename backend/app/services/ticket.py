"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TicketService(BaseModuleService):
    MODULE = "ticket"
    ENTITY = "票务单"
    OPERATION_TERM = "核对票务"
    LIST_FIELDS = ["关联场地", "票种类型", "发行数量", "售出数量", "剩余数量", "票价", "销售渠道", "备注说明"]
    REQUIRED_FIELDS = ["关联场地", "票种类型", "发行数量"]
    STATUS_ORDER = ["草稿", "待核对", "已核对", "已停售"]
    ACTION_RULES = {"核对票务": "已核对", "加发票种": "待核对", "停止售卖": "已停售"}
    NEGATIVE_ACTIONS = []
