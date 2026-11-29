"""场地改场通知与预定回单的领域服务：让两类单据复用统一的查询、动作和导出入口。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services import venue_flow


class VenueChangeService(BaseModuleService):
    MODULE = venue_flow.CHANGE_MODULE
    ENTITY = "改场通知"
    LIST_FIELDS = [
        "通知编号", "赛程单号", "关联赛事", "轮次", "对阵双方", "比赛日期", "原场地", "候选场地",
        "办理状态", "当前办理动作", "原场地释放时间", "候选场地生效时间", "回执编号",
        "已生成回执", "可执行动作", "发起人", "受理裁判", "调整原因",
    ]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = venue_flow.CHANGE_STATUSES
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS = ["已中止"]

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        rows = venue_flow.change_rows()
        filters = kwargs.get("filters") or {}
        for field, expected in filters.items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        keyword = kwargs.get("keyword")
        if keyword:
            rows = [
                row for row in rows
                if keyword.casefold() in str(row.get("通知编号", "")).casefold()
                or keyword.casefold() in str(row.get("赛程单号", "")).casefold()
            ]
        status = kwargs.get("status")
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        page = int(kwargs.get("page") or 1)
        size = int(kwargs.get("size") or 20)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        row = venue_flow._change_by_id(entry_id)
        return venue_flow.change_view(row) if row else None

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        return None, ["改场通知请通过赛程编排的调整场地入口发起"]

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        result = venue_flow.change_action(entry_id, action)
        if not result.get("ok"):
            return None, str(result.get("message", "改场通知办理失败"))
        return result.get("change"), str(result.get("message", ""))


class VenueBookingService(BaseModuleService):
    MODULE = venue_flow.BOOKING_MODULE
    ENTITY = "预定回单"
    LIST_FIELDS = [
        "回单号", "场地名称", "预定日期", "关联赛程", "关联赛事", "对阵双方", "用途", "来源",
        "回单类型", "申请人", "申请时间", "占用时间", "释放时间", "关联改场通知",
        "受理人", "受理时间", "结果说明", "冲突提示", "可执行动作",
    ]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = venue_flow.BOOKING_STATUSES
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS = ["已驳回"]

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        rows = venue_flow.booking_rows()
        filters = kwargs.get("filters") or {}
        for field, expected in filters.items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        keyword = kwargs.get("keyword")
        if keyword:
            rows = [
                row for row in rows
                if keyword.casefold() in str(row.get("回单号", "")).casefold()
                or keyword.casefold() in str(row.get("场地名称", "")).casefold()
            ]
        status = kwargs.get("status")
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        page = int(kwargs.get("page") or 1)
        size = int(kwargs.get("size") or 20)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        row = venue_flow._booking_by_id(entry_id)
        if row is None:
            return None
        view = dict(row)
        view["可执行动作"] = "、".join(venue_flow.booking_actions(row))
        return view

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action in ("受理预定", "受理"):
            result = venue_flow.review_booking(entry_id)
        elif action in ("释放回单", "释放"):
            result = venue_flow.release_booking(entry_id)
        else:
            return None, f"动作「{action}」不属于预定回单可执行范围"
        if not result.get("ok"):
            return None, str(result.get("message", "预定回单办理失败"))
        return result.get("booking"), str(result.get("message", ""))


class VenueReceiptService(BaseModuleService):
    """改场回执只读视图：场地管理和赛程编排核对同一份结果。"""

    MODULE = "venue_receipt"
    ENTITY = "改场回执"
    LIST_FIELDS = [
        "回执编号", "通知编号", "赛程单号", "关联赛事", "对阵双方", "比赛日期", "原场地", "候选场地",
        "改场结果", "对外生效场地", "原场地占用回单", "候选场地占用回单",
        "原场地释放时间", "候选场地生效时间", "办理裁判", "回执时间",
    ]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = ["已生成"]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        rows = venue_flow.receipt_rows()
        filters = kwargs.get("filters") or {}
        for field, expected in filters.items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        keyword = kwargs.get("keyword")
        if keyword:
            rows = [
                row for row in rows
                if keyword.casefold() in str(row.get("回执编号", "")).casefold()
                or keyword.casefold() in str(row.get("赛程单号", "")).casefold()
            ]
        status = kwargs.get("status")
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        page = int(kwargs.get("page") or 1)
        size = int(kwargs.get("size") or 20)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        for row in venue_flow.receipt_rows():
            if int(row.get("id", 0)) == int(entry_id):
                return row
        return None

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        return None, f"改场回执为只读结果，不能执行「{action}」；请在改场通知上办理"
