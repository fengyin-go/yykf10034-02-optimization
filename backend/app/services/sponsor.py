"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SponsorService(BaseModuleService):
    MODULE = "sponsor"
    ENTITY = "赞助单"
    OPERATION_TERM = "确认权益"
    LIST_FIELDS = ["赞助商名称", "赞助金额", "赞助形式", "权益内容", "签约日期", "合同状态", "执行进度", "备注说明"]
    REQUIRED_FIELDS = ["赞助商名称", "赞助金额", "赞助形式"]
    STATUS_ORDER = ["草稿", "待确认", "已生效", "已到期"]
    ACTION_RULES = {"确认权益": "已生效", "调整内容": "待确认", "终止合作": "已到期"}
    NEGATIVE_ACTIONS = []
