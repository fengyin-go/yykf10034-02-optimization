"""场地改场与预定回执接口：赛程编排、场地管理各自发起，回执统一核对。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import venue_flow

router = APIRouter(prefix="/api/venue-flow", tags=["场地改场与预定"])


class ChangeCreatePayload(BaseModel):
    target_venue: str = Field(min_length=1)
    operator: str = "赛事经理"
    reason: str = ""


class ScheduleChangeRequest(BaseModel):
    schedule_id: int
    target_venue: str = Field(min_length=1)
    operator: str = "赛事经理"
    reason: str = ""


class ChangeActionPayload(BaseModel):
    action: str
    operator: str = "裁判"
    note: str = ""


class BookingSubmitPayload(BaseModel):
    venue: str = Field(min_length=1)
    date: str = Field(min_length=1)
    schedule_id: str | int = ""
    event: str = ""
    teams: str = ""
    purpose: str = ""
    operator: str = "场地管理员"
    remark: str = ""


class BookingActionPayload(BaseModel):
    action: str = "受理预定"
    operator: str = "场地管理员"
    note: str = ""


class ConcurrentConfirmPayload(BaseModel):
    booking_ids: list[int] = Field(default_factory=list)
    operator: str = "场地管理员"


@router.get("/receipts")
def list_receipts() -> dict[str, Any]:
    """整改场回执清单。"""
    return {"items": venue_flow.receipt_rows()}


@router.get("/receipts/{schedule_id}")
def get_receipt(schedule_id: str) -> dict[str, Any]:
    """按赛程单号读取可核对的改场回执。"""
    receipt = venue_flow.latest_receipt_for_schedule(schedule_id)
    if not receipt:
        raise HTTPException(status_code=404, detail=f"赛程单 {schedule_id} 暂无改场回执")
    return receipt


@router.get("/schedules/{schedule_id}")
def get_schedule_view(schedule_id: int) -> dict[str, Any]:
    """赛程编排当前对外视图：对外生效场地 + 原通知办理状态。"""
    view = venue_flow.schedule_view(schedule_id)
    if view is None:
        raise HTTPException(status_code=404, detail=f"赛程单 {schedule_id} 不存在或已归档")
    return view


@router.get("/occupancy")
def get_occupancy(venue: str, date: str) -> dict[str, Any]:
    """查场地在某一天是否已有正式占用。"""
    return venue_flow.occupancy_of(venue, date)


@router.get("/changes")
def list_changes() -> dict[str, Any]:
    return {"items": venue_flow.change_rows()}


@router.post("/changes")
def create_change(payload: ScheduleChangeRequest) -> dict[str, Any]:
    """赛事经理调整已确认赛程：发出改到候选场地的通知。"""
    result = venue_flow.create_change(
        payload.schedule_id, payload.target_venue,
        operator=payload.operator, reason=payload.reason)
    if not result.get("ok"):
        raise HTTPException(status_code=409, detail=result.get("message"))
    return result


@router.post("/schedules/{schedule_id}/changes")
def create_change_for_schedule(schedule_id: int, payload: ChangeCreatePayload) -> dict[str, Any]:
    result = venue_flow.create_change(
        schedule_id, payload.target_venue, operator=payload.operator, reason=payload.reason)
    if not result.get("ok"):
        raise HTTPException(status_code=409, detail=result.get("message"))
    return result


@router.post("/changes/{change_id}/actions")
def run_change_action(change_id: int, payload: ChangeActionPayload) -> dict[str, Any]:
    """裁判在改场通知上受理、继续、重开、中止、完成或取消。"""
    result = venue_flow.change_action(
        change_id, payload.action, operator=payload.operator, note=payload.note)
    if not result.get("ok"):
        raise HTTPException(status_code=409, detail=result.get("message"))
    return result


@router.get("/bookings")
def list_bookings() -> dict[str, Any]:
    return {"items": venue_flow.booking_rows()}


@router.post("/bookings")
def submit_booking(payload: BookingSubmitPayload) -> dict[str, Any]:
    """场地管理员为某场比赛提交预定申请（此时只生成回单，不形成占用）。"""
    result = venue_flow.submit_booking(
        venue=payload.venue,
        date=payload.date,
        schedule_id=payload.schedule_id,
        event=payload.event,
        teams=payload.teams,
        purpose=payload.purpose,
        operator=payload.operator,
        remark=payload.remark,
    )
    if not result.get("ok"):
        raise HTTPException(status_code=409, detail=result.get("message"))
    return result


@router.post("/bookings/confirm")
def confirm_bookings(payload: ConcurrentConfirmPayload) -> dict[str, Any]:
    """两张申请同时提交确认：逐张受理，同一场地同一天只允许一张形成正式占用。"""
    if not payload.booking_ids:
        raise HTTPException(status_code=400, detail="需要提供至少一张预定回单")
    results = []
    for booking_id in payload.booking_ids:
        result = venue_flow.review_booking(booking_id, operator=payload.operator)
        results.append({
            "booking_id": booking_id,
            "ok": bool(result.get("ok")),
            "message": result.get("message", ""),
            "booking": result.get("booking"),
        })
    occupied = [
        item for item in results
        if item["ok"] and (item.get("booking") or {}).get("status") == venue_flow.BOOKING_ACTIVE_STATUS
    ]
    return {
        "ok": len(occupied) <= 1,
        "message": (
            f"同场地同日期共 {len(occupied)} 张回单形成正式占用"
            if len(occupied) <= 1
            else "存在多张回单同时形成正式占用"
        ),
        "results": results,
    }


@router.post("/bookings/{booking_id}/actions")
def run_booking_action(booking_id: int, payload: BookingActionPayload) -> dict[str, Any]:
    """场地管理受理预定：按改场回执和已有占用判定能否形成正式占用。"""
    if payload.action in ("受理预定", "受理"):
        result = venue_flow.review_booking(
            booking_id, operator=payload.operator, note=payload.note)
    elif payload.action in ("释放回单", "释放"):
        result = venue_flow.release_booking(
            booking_id, operator=payload.operator, note=payload.note)
    else:
        raise HTTPException(status_code=400, detail=f"动作「{payload.action}」不属于预定回单可执行范围")
    if not result.get("ok"):
        raise HTTPException(status_code=409, detail=result.get("message"))
    return result
