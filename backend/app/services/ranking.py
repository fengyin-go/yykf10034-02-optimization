"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RankingService(BaseModuleService):
    MODULE = "ranking"
    ENTITY = "排名单"
    OPERATION_TERM = "确认排名"
    LIST_FIELDS = ["关联赛事", "队伍名称", "总积分", "胜场数", "净胜分", "排名", "统计时间", "备注说明"]
    REQUIRED_FIELDS = ["关联赛事", "队伍名称", "总积分"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已公布"]
    ACTION_RULES = {"确认排名": "已确认", "重新计算": "待确认", "公布排名": "已公布"}
    NEGATIVE_ACTIONS = []
