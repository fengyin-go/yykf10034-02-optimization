"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MediaService(BaseModuleService):
    MODULE = "media"
    ENTITY = "媒体申请"
    OPERATION_TERM = "审批媒体"
    LIST_FIELDS = ["媒体名称", "采访类型", "申请日期", "采访场次", "设备清单", "审批状态", "采访区域", "备注说明"]
    REQUIRED_FIELDS = ["媒体名称", "采访类型", "申请日期"]
    STATUS_ORDER = ["草稿", "待审批", "已批准", "已签退"]
    ACTION_RULES = {"审批媒体": "已批准", "退回申请": "草稿", "签退媒体": "已签退"}
    NEGATIVE_ACTIONS = []
