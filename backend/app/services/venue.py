"""场地管理领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

跨模块联动：
  - 预定场地前先形成一张预定回单，受理时读取赛程编排的改场回执，
    判断原馆和候选馆能否继续约给其他比赛。
  - 同一场地同一天只允许一张回单形成正式占用。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services import venue_flow


class VenueService(BaseModuleService):
    MODULE = "venue"
    ENTITY = "场地"
    OPERATION_TERM = "预定场地"
    LIST_FIELDS = ["场地名称", "场地类型", "容纳人数", "场地位置", "当前状态", "预定日期", "维护情况", "备注说明"]
    REQUIRED_FIELDS = ["场地名称", "场地类型", "容纳人数"]
    STATUS_ORDER = ["草稿", "可用", "已预定", "维护中"]
    ACTION_RULES = {"预定场地": "已预定", "取消预定": "可用", "报修维护": "维护中"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "预定场地":
            return self._book_and_review(entry_id)
        entry, message = super().run_action(entry_id, action)
        if entry is None:
            return entry, message
        return entry, message

    def _book_and_review(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        """场地管理的「预定场地」动作：先出申请回单，再按回执与占用受理。

        只有回单形成正式占用才把场地改成已预定；冲突时场地保持原状态并带回冲突说明。
        """
        venue = super().get_entry(entry_id)
        if venue is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        venue_name = str(venue.get("场地名称", ""))
        booking_date = str(venue.get("预定日期", ""))

        submitted = venue_flow.submit_booking(
            venue=venue_name,
            date=booking_date,
            purpose=str(venue.get("备注说明") or "场地管理预定"),
            operator="场地管理员",
        )
        if not submitted.get("ok"):
            return None, str(submitted.get("message", "预定申请提交失败"))
        reviewed = venue_flow.review_booking(submitted["booking"]["id"], operator="场地管理员")
        if not reviewed.get("ok"):
            venue["abnormal"] = True
            note = f"预定未受理：{reviewed.get('message', '')}"
            if note not in str(venue.get("备注说明", "")):
                venue["备注说明"] = f"{venue.get('备注说明', '')} | {note}".strip(" |")
            return None, str(reviewed.get("message", "预定未受理"))

        venue["status"] = "已预定"
        venue["pending"] = False
        venue["abnormal"] = False
        venue["当前状态"] = "已预定"
        venue["备注说明"] = (
            f"{venue.get('备注说明', '')} | 占用回单 {reviewed['booking']['回单号']}"
        ).strip(" |")
        from app.services.cross_module import on_venue_booked
        cross_logs = on_venue_booked(venue)
        message = str(reviewed.get("message", "场地已预定"))
        if cross_logs:
            message += " | " + "；".join(cross_logs)
        return venue, message

    def book(
        self,
        entry_id: int,
        *,
        schedule_id: Any = "",
        event: str = "",
        teams: str = "",
        purpose: str = "",
        operator: str = "场地管理员",
        remark: str = "",
    ) -> dict[str, Any]:
        """场地管理员为某场比赛提交预定申请，生成可核对的回单。"""
        venue = super().get_entry(entry_id)
        if venue is None:
            return {"ok": False, "message": f"{self.ENTITY} {entry_id} 不存在或已归档"}
        return venue_flow.submit_booking(
            venue=str(venue.get("场地名称", "")),
            date=str(venue.get("预定日期", "")),
            schedule_id=schedule_id,
            event=event,
            teams=teams,
            purpose=purpose,
            operator=operator,
            remark=remark,
        )

    def domain_snapshot(self) -> dict[str, Any]:
        snapshot = super().domain_snapshot()
        snapshot["bookings"] = venue_flow.booking_rows()
        snapshot["receipts"] = venue_flow.receipt_rows()
        return snapshot
