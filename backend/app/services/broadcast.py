"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class BroadcastService(BaseModuleService):
    MODULE = "broadcast"
    ENTITY = "直播单"
    OPERATION_TERM = "确认直播"
    LIST_FIELDS = ["关联赛程", "直播平台", "解说人员", "直播时间", "观看人数", "录像链接", "直播状态", "备注说明"]
    REQUIRED_FIELDS = ["关联赛程", "直播平台", "解说人员"]
    STATUS_ORDER = ["草稿", "待确认", "直播中", "已结束"]
    ACTION_RULES = {"确认直播": "直播中", "调整场次": "待确认", "结束直播": "已结束"}
    NEGATIVE_ACTIONS = []
