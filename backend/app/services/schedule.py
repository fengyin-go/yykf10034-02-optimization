"""赛程编排领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

跨模块联动：
  - 确认赛程后自动更新排名统计的参赛场次。
  - 调整已确认赛程的场地时，生成改场通知并保留原场地占用；
    裁判在改场通知上继续/重开/完成，直到生成可核对的改场回执。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services import venue_flow


class ScheduleService(BaseModuleService):
    MODULE = "schedule"
    ENTITY = "赛程单"
    OPERATION_TERM = "确认赛程"
    LIST_FIELDS = ["关联赛事", "轮次", "比赛日期", "比赛场地", "对阵双方", "裁判人员", "赛程状态", "备注说明"]
    REQUIRED_FIELDS = ["关联赛事", "轮次", "比赛日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已结束"]
    ACTION_RULES = {"确认赛程": "已确认", "调整时间": "待确认", "标记结束": "已结束"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        if entry is None:
            return entry, message
        # 跨模块联动：确认赛程 → 更新排名统计参赛场次
        if action == "确认赛程":
            from app.services.cross_module import on_schedule_confirmed
            cross_logs = on_schedule_confirmed(entry)
            if cross_logs:
                message += " | " + "；".join(cross_logs)
        return entry, message

    def change_venue(
        self,
        entry_id: int,
        target_venue: str,
        *,
        operator: str = "赛事经理",
        reason: str = "",
    ) -> dict[str, Any]:
        """赛事经理调整已确认赛程的场地：只生成通知，不直接改对外赛程。"""
        return venue_flow.create_change(
            entry_id, target_venue, operator=operator, reason=reason)

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        """列表里也带场地提醒：哪些赛程被别的回单占了、哪些改场还在办理。"""
        rows, total = super().list_entries(**kwargs)
        views = []
        for row in rows:
            view = dict(row)
            change = venue_flow.latest_change_for_schedule(row.get("id"))
            view["改场通知办理状态"] = (change or {}).get("status", "")
            view["场地提醒"] = venue_flow.schedule_alerts(row.get("id"))
            views.append(view)
        return views, total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        """在赛程记录上附带整改场通知的办理状态和回执，方便重新打开时核对。"""
        entry = super().get_entry(entry_id)
        if entry is None:
            return None
        summary = venue_flow.schedule_change_summary(entry_id)
        # 复制一份再挂载联动字段，避免把派生数据写回仓库。
        view = dict(entry)
        view["改场通知"] = summary.get("改场通知")
        view["改场回执"] = summary.get("改场回执") or {}
        view["场地提醒"] = venue_flow.schedule_alerts(entry_id)
        return view

    def domain_snapshot(self) -> dict[str, Any]:
        snapshot = super().domain_snapshot()
        snapshot["venue_changes"] = venue_flow.change_rows()
        snapshot["venue_receipts"] = venue_flow.receipt_rows()
        return snapshot
