"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CertificateService(BaseModuleService):
    MODULE = "certificate"
    ENTITY = "证书单"
    OPERATION_TERM = "审核证书"
    LIST_FIELDS = ["获奖队伍", "证书类型", "颁发日期", "印制数量", "颁发状态", "设计稿", "发放记录", "备注说明"]
    REQUIRED_FIELDS = ["获奖队伍", "证书类型", "颁发日期"]
    STATUS_ORDER = ["草稿", "待审核", "已制作", "已颁发"]
    ACTION_RULES = {"审核证书": "已制作", "加印制作": "待审核", "登记颁发": "已颁发"}
    NEGATIVE_ACTIONS = []
