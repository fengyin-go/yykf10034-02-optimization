"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class VolunteerService(BaseModuleService):
    MODULE = "volunteer"
    ENTITY = "志愿者"
    OPERATION_TERM = "分配岗位"
    LIST_FIELDS = ["姓名", "性别", "联系电话", "服务时段", "分配岗位", "签到状态", "服务时长", "备注说明"]
    REQUIRED_FIELDS = ["姓名", "性别", "联系电话"]
    STATUS_ORDER = ["草稿", "待分配", "已到岗", "已离岗"]
    ACTION_RULES = {"分配岗位": "已到岗", "调整岗位": "待分配", "标记离岗": "已离岗"}
    NEGATIVE_ACTIONS = []
