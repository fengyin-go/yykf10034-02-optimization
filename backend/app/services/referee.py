"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RefereeService(BaseModuleService):
    MODULE = "referee"
    ENTITY = "裁判"
    OPERATION_TERM = "确认排班"
    LIST_FIELDS = ["裁判姓名", "裁判级别", "擅长项目", "可值裁日期", "已值裁场次", "评分", "状态", "备注说明"]
    REQUIRED_FIELDS = ["裁判姓名", "裁判级别", "擅长项目"]
    STATUS_ORDER = ["草稿", "待排班", "已排班", "已休息"]
    ACTION_RULES = {"确认排班": "已排班", "调整排班": "待排班", "标记休息": "已休息"}
    NEGATIVE_ACTIONS = []
