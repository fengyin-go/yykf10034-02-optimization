"""场地改场与预定回执的领域流程。

这里集中实现三件事，赛程编排和场地管理都只调用本模块：

1. 赛程改场通知：赛事经理调整已确认赛程后生成通知，由裁判受理、继续、重开、
   完成或取消。只有完成改场时才切换对外生效场地并释放原场地占用。
2. 场地预定回单：每一次场地占用/申请都会生成一张可核对的回单。受理按回单判定，
   同一场地同一天只允许一张回单形成正式占用。
3. 改场回执：改场有明确结果后生成，记录原场地释放、候选场地生效的时间与回单，
   场地管理受理其他预定时直接读取这张回执判断原馆和候选馆能否再约给其他比赛。

所有写操作都在同一把可重入锁内完成，保证两场同时提交确认时，
同一场地同一天只有一场形成正式占用。
"""
from __future__ import annotations

import re
import threading
from datetime import datetime
from typing import Any

from app.store import store

CHANGE_MODULE = "venue_change"
BOOKING_MODULE = "venue_booking"

# 改场通知仍在办理中的状态：这些状态下候选场地不对外释放给其他比赛。
CHANGE_OPEN_STATUSES = ("待办理", "办理中")
# 已中止也可以重新打开原通知，因此候选场地继续保留。
CHANGE_RESERVED_STATUSES = ("待办理", "办理中", "已中止")
CHANGE_STATUSES = ["待办理", "办理中", "已中止", "已完成", "已取消"]

BOOKING_STATUSES = ["申请中", "占用", "已驳回", "已释放"]
BOOKING_ACTIVE_STATUS = "占用"
BOOKING_PENDING_STATUS = "申请中"

# 同一进程内的受理锁：提交、确认、完成改场都要串行。
_LOCK = threading.RLock()


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _text(value: Any) -> str:
    return str(value or "").strip()


def _same_venue(left: Any, right: Any) -> bool:
    return _text(left).casefold() == _text(right).casefold()


def _same_date(left: Any, right: Any) -> bool:
    return _text(left) == _text(right) and bool(_text(left))


def _rows(module: str) -> list[dict[str, Any]]:
    return store.rows(module)


def _find(module: str, entry_id: Any) -> dict[str, Any] | None:
    try:
        wanted = int(entry_id)
    except (TypeError, ValueError):
        return None
    return store.find(module, wanted)


def _next_id(module: str) -> int:
    return max((int(row.get("id", 0)) for row in _rows(module)), default=0) + 1


def _append(module: str, entry: dict[str, Any]) -> dict[str, Any]:
    entry["id"] = _next_id(module)
    _rows(module).append(entry)
    return entry


def _receipt_no(prefix: str, date: str, rows: list[dict[str, Any]], field: str) -> str:
    compact = re.sub(r"\D", "", _text(date))[:8]
    if not compact:
        compact = datetime.now().strftime("%Y%m%d")
    used = {_text(row.get(field)) for row in rows}
    seq = len(rows) + 1
    while f"{prefix}-{compact}-{seq:04d}" in used:
        seq += 1
    return f"{prefix}-{compact}-{seq:04d}"


def _schedule_ref(value: Any) -> str | None:
    """赛程引用统一识别成字符串 id；兼容传「第1轮」或「对阵双方」。"""
    text = _text(value)
    if not text:
        return None
    if text.isdigit():
        return text if _find("schedule", text) is not None else None
    for row in _rows("schedule"):
        if (
            text in _text(row.get("轮次"))
            or text in _text(row.get("对阵双方"))
            or text == _text(row.get("关联赛事"))
        ):
            return str(row.get("id"))
    return None


def _booking_by_id(value: Any) -> dict[str, Any] | None:
    return _find(BOOKING_MODULE, value)


def _bookings(venue: str = "", date: str = "") -> list[dict[str, Any]]:
    rows = list(_rows(BOOKING_MODULE))
    if venue:
        rows = [row for row in rows if _same_venue(row.get("场地名称"), venue)]
    if date:
        rows = [row for row in rows if _same_date(row.get("预定日期"), date)]
    return rows


def _active_occupancy(
    venue: str,
    date: str,
    *,
    ignore_booking_id: int | None = None,
) -> dict[str, Any] | None:
    for row in _bookings(venue, date):
        if row.get("status") != BOOKING_ACTIVE_STATUS:
            continue
        if ignore_booking_id is not None and int(row.get("id", 0)) == ignore_booking_id:
            continue
        return row
    return None


def _change_by_id(value: Any) -> dict[str, Any] | None:
    return _find(CHANGE_MODULE, value)


def _changes_for_schedule(schedule_id: Any) -> list[dict[str, Any]]:
    wanted = _text(schedule_id)
    return [row for row in _rows(CHANGE_MODULE) if _text(row.get("赛程单号")) == wanted]


def latest_change_for_schedule(schedule_id: Any) -> dict[str, Any] | None:
    rows = _changes_for_schedule(schedule_id)
    if not rows:
        return None
    return max(rows, key=lambda row: int(row.get("id", 0)))


def active_change_for_schedule(schedule_id: Any) -> dict[str, Any] | None:
    for row in sorted(_rows(CHANGE_MODULE), key=lambda item: int(item.get("id", 0)), reverse=True):
        if (
            _text(row.get("赛程单号")) == _text(schedule_id)
            and row.get("status") in CHANGE_RESERVED_STATUSES
        ):
            return row
    return None


def change_available_actions(change: dict[str, Any]) -> list[str]:
    """裁判在重新打开赛程时能看到原通知还能继续哪些动作。"""
    status = _text(change.get("status"))
    if status == "待办理":
        return ["受理", "完成改场", "取消改场"]
    if status == "办理中":
        return ["继续办理", "中止办理", "完成改场", "取消改场"]
    if status == "已中止":
        return ["重新打开", "取消改场"]
    return []


def change_view(change: dict[str, Any]) -> dict[str, Any]:
    """在通知原始字段上补充办理状态视图，供赛程编排和裁判核对。"""
    view = dict(change)
    view["可用动作"] = change_available_actions(change)
    view["是否办理中"] = change.get("status") in CHANGE_OPEN_STATUSES
    view["原馆占用是否已释放"] = bool(_text(change.get("原场地释放时间")))
    view["回执已生成"] = bool(_text(change.get("改场回执")))
    return view


def schedule_view(schedule_id: Any) -> dict[str, Any] | None:
    """赛程编排对外可见的赛程：比赛场地始终是当前生效的那一个。"""
    schedule = _find("schedule", schedule_id)
    if schedule is None:
        return None
    latest = latest_change_for_schedule(schedule.get("id"))
    active = active_change_for_schedule(schedule.get("id"))
    notice = active or latest
    return {
        "赛程单号": str(schedule.get("id")),
        "关联赛事": schedule.get("关联赛事", ""),
        "轮次": schedule.get("轮次", ""),
        "对阵双方": schedule.get("对阵双方", ""),
        "比赛日期": schedule.get("比赛日期", ""),
        "比赛场地": schedule.get("比赛场地", ""),
        "赛程状态": schedule.get("status", ""),
        "改场通知": change_view(notice) if notice else None,
        "原通知办理状态": (notice or {}).get("status", ""),
        "原通知当前动作": (notice or {}).get("当前办理动作", ""),
        "可继续的原动作": change_available_actions(notice) if notice else [],
        "改场回执": (latest or {}).get("回执内容", {}) if latest else {},
        "原馆占用是否已释放": bool((latest or {}).get("原场地释放时间")),
        "场地提醒": schedule_alerts(schedule.get("id")),
    }


def schedule_alerts(schedule_id: Any) -> list[str]:
    """赛程编排上的场地冲突提醒：把改场回执、占用回单和赛程占用放在同一处核对。"""
    schedule = _find("schedule", schedule_id)
    if schedule is None:
        return []
    alerts: list[str] = []
    venue = _text(schedule.get("比赛场地"))
    date = _text(schedule.get("比赛日期"))
    active = _active_occupancy(venue, date)
    own_booking = None
    if active is not None:
        if _text(active.get("关联赛程")) == _text(schedule.get("id")):
            own_booking = active
        else:
            alerts.append(
                f"场地冲突：对外场地「{venue}」在 {date} 已被回单 {active.get('回单号')}"
                f"（{active.get('用途')}）占用"
            )
    change = active_change_for_schedule(schedule.get("id"))
    if change is not None:
        alerts.append(
            f"改场通知 {change.get('通知编号')} 状态为「{change.get('status')}」，"
            f"对外场地暂为「{venue}」，原场地「{change.get('原场地')}」占用未释放"
        )
    latest = latest_change_for_schedule(schedule.get("id"))
    if latest is not None and _text(latest.get("改场回执")):
        receipt = latest.get("回执内容") or {}
        alerts.append(
            f"改场回执 {receipt.get('回执编号')}：{receipt.get('改场结果')}，"
            f"对外生效场地「{receipt.get('对外生效场地')}」"
            + (f"，原场地已于 {receipt.get('原场地释放时间')} 释放" if receipt.get("原场地释放时间") else "，原场地未释放")
        )
    elif own_booking is not None:
        alerts.append(
            f"场地「{venue}」在 {date} 由回单 {own_booking.get('回单号')} 正式占用，改场尚无明确结果"
        )
    return alerts


def _find_booking_for_change(change: dict[str, Any], venue: str) -> dict[str, Any] | None:
    change_id = int(change.get("id", 0))
    for row in _rows(BOOKING_MODULE):
        if int(row.get("关联改场", 0) or 0) != change_id:
            continue
        if _same_venue(row.get("场地名称"), venue):
            return row
    return None


def _ensure_original_booking(change: dict[str, Any]) -> dict[str, Any]:
    """原场地占用先落一张占用回单；改场没有明确结果前不释放。"""
    venue = _text(change.get("原场地"))
    date = _text(change.get("比赛日期"))
    schedule_id = _text(change.get("赛程单号"))
    existing = _find_booking_for_change(change, venue)
    if existing is not None:
        change["原预定回单"] = str(existing["id"])
        return existing

    for row in _bookings(venue, date):
        if (row.get("status") == BOOKING_ACTIVE_STATUS
                and _text(row.get("关联赛程")) == schedule_id
                and _same_date(row.get("预定日期"), date)):
            row["关联改场"] = int(change.get("id", 0))
            change["原预定回单"] = str(row["id"])
            return row

    # 发起时如果原馆已经被别的回单占着，先记下冲突，交给裁判在改场里一并处理。
    rival = _active_occupancy(venue, date)
    conflict = (
        f"发起改场时原场地「{venue}」{date} 已被回单 {rival.get('回单号')} 占用，请核对"
        if rival is not None else ""
    )

    now = _now()
    booking = _append(BOOKING_MODULE, {
        "status": BOOKING_ACTIVE_STATUS,
        "pending": False,
        "abnormal": bool(conflict),
        "回单号": _receipt_no("BK", date, _rows(BOOKING_MODULE), "回单号"),
        "场地名称": venue,
        "预定日期": date,
        "关联赛程": schedule_id,
        "关联赛事": change.get("关联赛事", ""),
        "对阵双方": change.get("对阵双方", ""),
        "用途": "赛程占用（改场前原场地）",
        "申请人": change.get("发起人", ""),
        "申请时间": change.get("发起时间", now),
        "来源": "赛程占用",
        "关联改场": int(change.get("id", 0)),
        "受理人": "系统",
        "受理时间": now,
        "占用时间": now,
        "释放时间": "",
        "结果说明": f"赛程单 {schedule_id} 的原有场地占用，待改场通知 {change.get('通知编号', '')} 有明确结果后处理",
        "冲突提示": conflict,
    })
    change["原预定回单"] = str(booking["id"])
    if conflict:
        change["冲突提示"] = conflict
    return booking


def _reserve_candidate_booking(change: dict[str, Any]) -> dict[str, Any]:
    """候选场地的申请回单：只登记申请，改场完成后才转为正式占用。"""
    venue = _text(change.get("候选场地"))
    date = _text(change.get("比赛日期"))
    existing = _find_booking_for_change(change, venue)
    if existing is not None:
        change["候选预定回单"] = str(existing["id"])
        return existing

    now = _now()
    booking = _append(BOOKING_MODULE, {
        "status": BOOKING_PENDING_STATUS,
        "pending": True,
        "abnormal": False,
        "回单号": _receipt_no("BK", date, _rows(BOOKING_MODULE), "回单号"),
        "场地名称": venue,
        "预定日期": date,
        "关联赛程": _text(change.get("赛程单号")),
        "关联赛事": change.get("关联赛事", ""),
        "对阵双方": change.get("对阵双方", ""),
        "用途": "赛程改场候选场地",
        "申请人": change.get("发起人", ""),
        "申请时间": change.get("发起时间", now),
        "来源": "赛程改场",
        "关联改场": int(change.get("id", 0)),
        "受理人": "",
        "受理时间": "",
        "占用时间": "",
        "释放时间": "",
        "结果说明": f"等待改场通知 {change.get('通知编号', '')} 办理完成",
        "冲突提示": "",
    })
    change["候选预定回单"] = str(booking["id"])
    return booking


# ═══════════════════════════════════════════════════════════════
# 改场通知：发起 / 受理 / 继续 / 重开 / 中止 / 完成 / 取消
# ═══════════════════════════════════════════════════════════════
def create_change(
    schedule_id: Any,
    target_venue: str,
    *,
    operator: str = "赛事经理",
    reason: str = "",
) -> dict[str, Any]:
    """赛事经理调整已确认赛程后，生成一张改到候选场地的通知。"""
    with _LOCK:
        schedule = _find("schedule", _schedule_ref(schedule_id))
        if schedule is None:
            return {"ok": False, "message": f"赛程单 {schedule_id} 不存在或已归档"}
        if schedule.get("status") != "已确认":
            return {"ok": False, "message": "只有已确认的赛程才能发起改场通知"}
        target = _text(target_venue)
        if not target:
            return {"ok": False, "message": "改场通知必须指定候选场地"}
        if _same_venue(schedule.get("比赛场地"), target):
            return {"ok": False, "message": "候选场地与当前比赛场地相同，无需改场"}

        active = active_change_for_schedule(schedule.get("id"))
        if active is not None:
            return {
                "ok": False,
                "message": f"赛程单 {schedule.get('id')} 已有改场通知 {active.get('通知编号')}"
                           f"（{active.get('status')}），请先办理或取消原通知",
                "change": active,
            }

        date = _text(schedule.get("比赛日期"))
        change = _append(CHANGE_MODULE, {
            "status": "待办理",
            "pending": True,
            "abnormal": False,
            "通知编号": _receipt_no("VC", date, _rows(CHANGE_MODULE), "通知编号"),
            "赛程单号": str(schedule.get("id")),
            "关联赛事": schedule.get("关联赛事", ""),
            "轮次": schedule.get("轮次", ""),
            "对阵双方": schedule.get("对阵双方", ""),
            "比赛日期": date,
            "原场地": schedule.get("比赛场地", ""),
            "候选场地": target,
            "发起人": operator,
            "发起时间": _now(),
            "调整原因": _text(reason) or "赛事经理调整已确认赛程",
            "受理裁判": "",
            "受理时间": "",
            "当前办理动作": "发起改场通知",
            "已完成动作": "",
            "原预定回单": "",
            "候选预定回单": "",
            "原场地释放时间": "",
            "候选场地生效时间": "",
            "改场回执": "",
            "回执内容": {},
            "处理记录": [{
                "时间": _now(),
                "动作": "发起改场通知",
                "办理人": operator,
                "办理状态": "待办理",
                "说明": f"由「{schedule.get('比赛场地')}」改到「{target}」，等待裁判受理",
            }],
        })
        original = _ensure_original_booking(change)
        candidate = _reserve_candidate_booking(change)
        return {
            "ok": True,
            "message": (
                f"改场通知 {change['通知编号']} 已发出：赛程单 {change['赛程单号']} "
                f"「{change['原场地']}」→「{change['候选场地']}」；"
                f"原场地占用回单 {original['回单号']} 保持占用，候选场地申请回单 {candidate['回单号']} 待办理"
            ),
            "change": change_view(change),
        }


def _record(change: dict[str, Any], action: str, operator: str, note: str) -> None:
    change.setdefault("处理记录", []).append({
        "时间": _now(),
        "动作": action,
        "办理人": operator,
        "办理状态": change.get("status", ""),
        "说明": note,
    })
    change["当前办理动作"] = action
    completed = [row.get("动作", "") for row in change.get("处理记录", [])]
    change["已完成动作"] = " → ".join(item for item in completed if item)


def _sync_pending(change: dict[str, Any]) -> None:
    change["pending"] = change.get("status") in CHANGE_RESERVED_STATUSES
    change["abnormal"] = change.get("status") == "已中止"


def _release_original(change: dict[str, Any], note: str) -> dict[str, Any] | None:
    booking = _find_booking_for_change(change, _text(change.get("原场地")))
    if booking is None:
        return None
    now = _now()
    if booking.get("status") == BOOKING_ACTIVE_STATUS:
        booking["status"] = "已释放"
        booking["pending"] = False
        booking["释放时间"] = now
        booking["结果说明"] = note
    return booking


def _occupy_candidate(change: dict[str, Any], note: str) -> dict[str, Any] | None:
    booking = _find_booking_for_change(change, _text(change.get("候选场地")))
    if booking is None:
        return None
    now = _now()
    if booking.get("status") in (BOOKING_PENDING_STATUS, "已驳回"):
        booking["status"] = BOOKING_ACTIVE_STATUS
        booking["pending"] = False
        booking["abnormal"] = False
        booking["占用时间"] = now
        booking["受理人"] = change.get("受理裁判") or change.get("发起人", "")
        booking["受理时间"] = now
        booking["结果说明"] = note
    return booking


def _build_receipt(change: dict[str, Any]) -> dict[str, Any]:
    original = _find_booking_for_change(change, _text(change.get("原场地")))
    candidate = _find_booking_for_change(change, _text(change.get("候选场地")))
    result = "无明确结果"
    if change.get("status") == "已完成":
        result = "改到候选场地"
    elif change.get("status") == "已取消":
        result = "维持原场地"
    receipt = {
        "回执编号": _text(change.get("回执编号")) or f"HZ-{change.get('通知编号', '')}",
        "通知编号": change.get("通知编号", ""),
        "赛程单号": change.get("赛程单号", ""),
        "关联赛事": change.get("关联赛事", ""),
        "对阵双方": change.get("对阵双方", ""),
        "比赛日期": change.get("比赛日期", ""),
        "原场地": change.get("原场地", ""),
        "候选场地": change.get("候选场地", ""),
        "改场结果": result,
        "对外生效场地": change.get("生效场地", change.get("原场地", "")),
        "原场地占用回单": original.get("回单号", "") if original else change.get("原预定回单", ""),
        "候选场地占用回单": (
            (candidate.get("回单号", "") if candidate else change.get("候选预定回单", ""))
            if change.get("status") == "已完成"
            else "—（候选场地申请已作废，未形成占用）"
        ),
        "原场地释放时间": change.get("原场地释放时间", ""),
        "候选场地生效时间": change.get("候选场地生效时间", ""),
        "原场地可否再约": "可以" if change.get("status") == "已完成" else "不可以，仍由本赛程占用",
        "候选场地可否再约": "不可以，已由本赛程占用" if change.get("status") == "已完成" else "可以",
        "办理裁判": change.get("受理裁判", ""),
        "回执时间": _now(),
    }
    return receipt


def _complete_change(change: dict[str, Any], operator: str, note: str) -> dict[str, Any]:
    """完成改场前，先在候选馆上抢正式占用；这场竞争输了就不能完成。"""
    candidate = _find_booking_for_change(change, _text(change.get("候选场地")))
    if candidate is not None:
        if candidate.get("status") == BOOKING_PENDING_STATUS:
            # 裁判直接完成改场时，候选回单在这里按同一把锁参与竞争。
            reviewed = review_booking(candidate["id"], operator=change.get("受理裁判") or operator)
            if not reviewed.get("ok"):
                change["冲突提示"] = str(reviewed.get("message", "候选场地未受理"))
                _record(change, "完成改场", operator, change["冲突提示"])
                _sync_pending(change)
                return {
                    "ok": False,
                    "message": (
                        f"改场通知 {change.get('通知编号')} 不能完成：{change['冲突提示']}；"
                        f"原场地「{change.get('原场地')}」继续保留，请改约候选场地或取消改场"
                    ),
                    "change": change_view(change),
                }
        other = _active_occupancy(
            _text(candidate.get("场地名称")),
            _text(candidate.get("预定日期")),
            ignore_booking_id=int(candidate.get("id", 0)),
        )
        if other is not None:
            change["status"] = "办理中"
            change["冲突提示"] = (
                f"候选场地「{candidate.get('场地名称')}」已被占用回单 {other.get('回单号')} 正式占用，"
                f"改场通知暂时无法完成"
            )
            _record(change, "完成改场", operator, change["冲突提示"])
            _sync_pending(change)
            return {
                "ok": False,
                "message": (
                    f"改场通知 {change.get('通知编号')} 不能完成：候选场地「{candidate.get('场地名称')}」"
                    f"已由回单 {other.get('回单号')} 形成正式占用；原场地「{change.get('原场地')}」继续保留，"
                    f"请改约候选场地或取消改场"
                ),
                "change": change_view(change),
            }

    change["status"] = "已完成"
    change["pending"] = False
    change["abnormal"] = False
    change["回执编号"] = change.get("回执编号") or f"HZ-{change.get('通知编号', '')}"
    change["生效场地"] = _text(change.get("候选场地"))
    change["候选场地生效时间"] = _now()
    _occupy_candidate(change, f"改场通知 {change.get('通知编号', '')} 已完成，候选场地正式占用")
    original = _release_original(
        change,
        f"改场通知 {change.get('通知编号', '')} 已完成，原场地在改场完成后释放",
    )
    change["原场地释放时间"] = (original or {}).get("释放时间", "") or _now()
    schedule = _find("schedule", change.get("赛程单号"))
    if schedule is not None:
        schedule["比赛场地"] = _text(change.get("候选场地"))
        schedule["备注说明"] = (
            f"{_text(schedule.get('备注说明'))} | 改场 {change.get('通知编号', '')}："
            f"{change.get('原场地', '')} → {change.get('候选场地', '')}"
        ).strip(" |")

    receipt = _build_receipt(change)
    change["回执内容"] = receipt
    change["改场回执"] = receipt["回执编号"]
    _record(change, "生成改场回执", operator, note or "改场完成，切换对外场地并释放原馆")
    return {"ok": True, "change": change, "receipt": receipt}


def _cancel_change(change: dict[str, Any], operator: str, note: str) -> dict[str, Any]:
    """取消改场：维持原场地对外生效，原馆占用不释放；候选场地申请作废。"""
    change["status"] = "已取消"
    change["pending"] = False
    change["abnormal"] = False
    change["回执编号"] = change.get("回执编号") or f"HZ-{change.get('通知编号', '')}"
    change["生效场地"] = change.get("原场地", "")
    original = _find_booking_for_change(change, _text(change.get("原场地")))
    if original is not None and original.get("status") == BOOKING_ACTIVE_STATUS:
        original["结果说明"] = f"改场通知 {change.get('通知编号', '')} 已取消，原场地继续对外生效，不释放"
    candidate = _find_booking_for_change(change, _text(change.get("候选场地")))
    if candidate is not None and candidate.get("status") in (BOOKING_PENDING_STATUS, BOOKING_ACTIVE_STATUS):
        candidate["status"] = "已释放"
        candidate["pending"] = False
        candidate["释放时间"] = _now()
        candidate["结果说明"] = f"改场通知 {change.get('通知编号', '')} 已取消，候选场地申请作废"

    receipt = _build_receipt(change)
    change["回执内容"] = receipt
    change["改场回执"] = receipt["回执编号"]
    _record(change, "生成改场回执", operator, note or "取消改场，维持原场地对外生效")
    return {"ok": True, "change": change, "receipt": receipt}


def _run_change_action(
    change: dict[str, Any],
    action: str,
    *,
    operator: str = "",
    note: str = "",
) -> dict[str, Any]:
    status = _text(change.get("status"))
    performer = operator or "裁判"
    if action in ("受理", "继续办理", "重新打开"):
        if status == "待办理" and action == "受理":
            change["status"] = "办理中"
            change.setdefault("受理裁判", performer)
            change["受理裁判"] = change.get("受理裁判") or performer
            change["受理时间"] = change.get("受理时间") or _now()
            _record(change, "受理", performer, note or "裁判受理改场通知，原场地继续保留占用")
        elif status == "办理中" or action == "继续办理":
            change["status"] = "办理中"
            if action != "继续办理":
                return {"ok": False, "message": f"改场通知 {change.get('通知编号')} 当前状态为「{status}」，无需受理"}
            _record(change, "继续办理", performer, note or "裁判继续办理原通知")
        elif status == "已中止" and action == "重新打开":
            change["status"] = "办理中"
            change["受理裁判"] = change.get("受理裁判") or performer
            _record(change, "重新打开", performer, note or "裁判重新打开原通知，原动作仍可继续")
        else:
            return {"ok": False, "message": f"改场通知 {change.get('通知编号')} 当前状态为「{status}」，不能执行「{action}」"}
        _sync_pending(change)
        return {"ok": True, "message": f"改场通知 {change.get('通知编号')} 已{action}，办理状态：{change['status']}", "change": change_view(change)}

    if action == "中止办理":
        if status != "办理中":
            return {"ok": False, "message": "只有办理中的改场通知才能中止，已中止的通知可重新打开"}
        change["status"] = "已中止"
        _record(change, "中止办理", performer, note or "裁判中止办理，原通知保留可重新打开")
        _sync_pending(change)
        return {"ok": True, "message": f"改场通知 {change.get('通知编号')} 已中止，可重新打开继续原动作", "change": change_view(change)}

    if action == "完成改场":
        if status not in ("待办理", "办理中"):
            return {"ok": False, "message": f"改场通知 {change.get('通知编号')} 当前状态为「{status}」，不能完成"}
        if not _text(change.get("受理裁判")):
            change["受理裁判"] = performer
            change["受理时间"] = change.get("受理时间") or _now()
        result = _complete_change(change, performer, note)
        _sync_pending(change)
        if not result.get("ok"):
            return result
        receipt = result["receipt"]
        return {
            "ok": True,
            "message": (
                f"改场通知 {change.get('通知编号')} 已完成：对外生效场地为「{receipt.get('对外生效场地')}」，"
                f"原场地释放时间 {receipt.get('原场地释放时间')}；改场回执 {receipt.get('回执编号')}"
            ),
            "change": change_view(change),
            "receipt": receipt,
        }

    if action == "取消改场":
        if status not in ("待办理", "办理中", "已中止"):
            return {"ok": False, "message": f"改场通知 {change.get('通知编号')} 当前状态为「{status}」，不能取消"}
        result = _cancel_change(change, performer, note)
        _sync_pending(change)
        receipt = result["receipt"]
        return {
            "ok": True,
            "message": (
                f"改场通知 {change.get('通知编号')} 已取消：对外生效场地维持「{receipt.get('对外生效场地')}」，"
                f"原场地占用不释放；改场回执 {receipt.get('回执编号')}"
            ),
            "change": change_view(change),
            "receipt": receipt,
        }

    return {"ok": False, "message": f"动作「{action}」不属于改场通知可执行范围"}


# ═══════════════════════════════════════════════════════════════
# 场地预定：提交申请 / 受理（按改场回执判定）/ 退回 / 释放
# ═══════════════════════════════════════════════════════════════
def latest_receipt_for_schedule(schedule_id: Any) -> dict[str, Any]:
    """赛程编排里的改场回执：场地管理受理预定时据此判定原馆和候选馆能否继续约出。"""
    schedule = _find("schedule", _schedule_ref(schedule_id))
    real_id = str(schedule.get("id")) if schedule else _text(schedule_id)
    latest = latest_change_for_schedule(real_id)
    if latest is None:
        return {}
    if _text(latest.get("改场回执")):
        return dict(latest.get("回执内容") or {})
    if latest.get("status") in CHANGE_OPEN_STATUSES + ("已中止",):
        return {
            "回执编号": "",
            "通知编号": latest.get("通知编号", ""),
            "赛程单号": real_id,
            "原场地": latest.get("原场地", ""),
            "候选场地": latest.get("候选场地", ""),
            "改场结果": "办理中，尚无回执",
            "对外生效场地": _find("schedule", real_id).get("比赛场地", "") if _find("schedule", real_id) else latest.get("原场地", ""),
            "原场地释放时间": "",
            "候选场地生效时间": "",
        }
    return {}


def _receipt_notes(venue: str, date: str) -> list[str]:
    """列出与这块场地相关的改场回执说明，供受理时在回单上留痕核对。"""
    notes: list[str] = []
    for change in _rows(CHANGE_MODULE):
        if not _text(change.get("改场回执")):
            continue
        if not _same_date(change.get("比赛日期"), date):
            continue
        receipt = change.get("回执内容") or {}
        if _same_venue(change.get("原场地"), venue):
            if receipt.get("改场结果") == "改到候选场地":
                notes.append(f"原场地已于 {receipt.get('原场地释放时间')} 释放（回执 {receipt.get('回执编号')}）")
            elif receipt.get("改场结果") == "维持原场地":
                notes.append(f"改场已取消，原场地继续生效（回执 {receipt.get('回执编号')}）")
        if _same_venue(change.get("候选场地"), venue) and receipt.get("改场结果") == "改到候选场地":
            notes.append(f"候选场地已由赛程单 {receipt.get('赛程单号')} 占用（回执 {receipt.get('回执编号')}）")
    return notes


def _receipt_verdict(venue: str, date: str) -> tuple[bool | None, str]:
    """按赛程编排里的改场回执，判断这块场地同一天还能不能约给其他比赛。

    返回 (是否可约, 说明)：None 表示没有相关回执，交给后续占用判定。
    """
    for change in sorted(_rows(CHANGE_MODULE), key=lambda row: int(row.get("id", 0)), reverse=True):
        if not _text(change.get("改场回执")):
            continue
        if not _same_date(change.get("比赛日期"), date):
            continue
        receipt = change.get("回执内容") or {}
        result = _text(receipt.get("改场结果"))
        original = _text(change.get("原场地"))
        candidate = _text(change.get("候选场地"))
        schedule_id = _text(receipt.get("赛程单号"))
        if result == "改到候选场地":
            if _same_venue(venue, candidate):
                return False, (
                    f"改场回执 {receipt.get('回执编号')} 显示候选场地「{candidate}」已由赛程单"
                    f" {schedule_id} 正式占用（生效时间 {receipt.get('候选场地生效时间')}），不能再约给其他比赛"
                )
            if _same_venue(venue, original):
                return True, (
                    f"改场回执 {receipt.get('回执编号')} 显示原场地「{original}」已于"
                    f" {receipt.get('原场地释放时间')} 释放，可以约给其他比赛"
                )
        elif result == "维持原场地":
            if _same_venue(venue, original):
                return False, (
                    f"改场回执 {receipt.get('回执编号')} 显示改场已取消，赛程单 {schedule_id} "
                    f"继续使用原场地「{original}」，原馆未释放，不能再约给其他比赛"
                )
            if _same_venue(venue, candidate):
                return False, (
                    f"改场回执 {receipt.get('回执编号')} 显示候选场地「{candidate}」的改场已取消，"
                    f"席位已作废，需重新提交预定申请"
                )
    return None, ""


def _check_booking_capacity(booking: dict[str, Any]) -> tuple[bool, str]:
    """判定这张预定回单能否形成正式占用；返回 (是否可占用, 说明)。"""
    venue = _text(booking.get("场地名称"))
    date = _text(booking.get("预定日期"))
    booking_id = int(booking.get("id", 0))
    if not venue or not date:
        return False, "预定回单缺少场地名称或预定日期，无法受理"

    # 先按改场回执判定原馆/候选馆能否继续约给其他比赛。
    verdict, receipt_note = _receipt_verdict(venue, date)
    if verdict is False:
        return False, receipt_note

    other = _active_occupancy(venue, date, ignore_booking_id=booking_id)
    if other is not None:
        return False, (
            f"场地「{venue}」在 {date} 已有正式占用回单 {other.get('回单号')}"
            f"（{other.get('用途')} / 赛程单 {other.get('关联赛程') or '—'}），"
            f"本回单 {booking.get('回单号')} 不能形成占用"
        )

    # 改场候选场的回单，本来就是给这场改场占的：候选馆还没切换成对外场地，
    # 不能按「赛程当前对外场地」把它挡掉，否则等于提前内定，另一场比赛就没得竞争。
    change = _change_by_id(booking.get("关联改场")) if int(booking.get("关联改场", 0) or 0) else None
    is_change_candidate = (
        change is not None
        and change.get("status") in CHANGE_RESERVED_STATUSES
        and _same_venue(change.get("候选场地"), venue)
    )

    linked_schedule = _text(booking.get("关联赛程"))
    receipt = latest_receipt_for_schedule(linked_schedule) if linked_schedule else {}
    if receipt:
        result = _text(receipt.get("改场结果"))
        original = _text(receipt.get("原场地"))
        candidate = _text(receipt.get("候选场地"))
        effective = _text(receipt.get("对外生效场地"))
        if result == "改到候选场地":
            if _same_venue(venue, original) and not _same_venue(venue, effective):
                return False, (
                    f"改场回执 {receipt.get('回执编号')} 显示赛程单 {receipt.get('赛程单号')} 已搬到"
                    f"「{effective}」，原场地「{original}」已于 {receipt.get('原场地释放时间')} 释放，"
                    f"可以约给其他比赛；但本回单关联的仍是该赛程，不能重复占用原场地"
                )
            if _same_venue(venue, candidate) or _same_venue(venue, effective):
                return False, (
                    f"改场回执 {receipt.get('回执编号')} 显示候选场地「{candidate}」已由赛程单"
                    f" {receipt.get('赛程单号')} 正式占用（生效时间 {receipt.get('候选场地生效时间')}），不能再约给本回单"
                )
        elif result == "维持原场地":
            if _same_venue(venue, original):
                return False, (
                    f"改场回执 {receipt.get('回执编号')} 显示改场已取消，赛程单 {receipt.get('赛程单号')} "
                    f"继续使用原场地「{original}」，原馆未释放，不能再约给本回单"
                )
            if _same_venue(venue, candidate):
                return False, (
                    f"改场回执 {receipt.get('回执编号')} 显示候选场地「{candidate}」的改场已取消，"
                    f"本回单与该赛程无关，需重新提交"
                )
        elif result == "办理中，尚无回执":
            if _same_venue(venue, original) and not _same_venue(venue, _text(receipt.get("候选场地"))):
                return False, (
                    f"改场通知 {receipt.get('通知编号')} 仍在办理，原场地「{original}」占用"
                    f"要等改场有明确结果后才能释放"
                )

    # 原馆未释放/候选馆已生效这类结论只看改场回执，不看还在办理的通知；
    # 办理中的通知只占用原馆，候选馆仍按先到先得竞争。
    if linked_schedule and not is_change_candidate:
        schedule = _find("schedule", linked_schedule)
        if schedule is not None and not _same_venue(schedule.get("比赛场地"), venue):
            return False, (
                f"赛程单 {linked_schedule} 当前对外生效场地为「{schedule.get('比赛场地')}」，"
                f"不能为它占用「{venue}」"
            )

    return True, ""


def submit_booking(
    *,
    venue: str,
    date: str,
    schedule_id: Any = "",
    event: str = "",
    teams: str = "",
    purpose: str = "",
    operator: str = "场地管理员",
    remark: str = "",
) -> dict[str, Any]:
    """场地管理员提交一张预定申请回单，此时还不形成正式占用。"""
    with _LOCK:
        venue_name = _text(venue)
        booking_date = _text(date)
        if not venue_name or not booking_date:
            return {"ok": False, "message": "预定申请必须填写场地名称和预定日期"}
        ref = _schedule_ref(schedule_id) or ""
        row = _append(BOOKING_MODULE, {
            "status": BOOKING_PENDING_STATUS,
            "pending": True,
            "abnormal": False,
            "回单号": _receipt_no("BK", booking_date, _rows(BOOKING_MODULE), "回单号"),
            "场地名称": venue_name,
            "预定日期": booking_date,
            "关联赛程": ref,
            "关联赛事": _text(event),
            "对阵双方": _text(teams),
            "用途": _text(purpose) or "临时预定",
            "申请人": _text(operator),
            "申请时间": _now(),
            "来源": "场地管理申请",
            "关联改场": 0,
            "受理人": "",
            "受理时间": "",
            "占用时间": "",
            "释放时间": "",
            "结果说明": _text(remark) or "已提交申请，等待受理",
            "冲突提示": "",
        })
        return {
            "ok": True,
            "message": f"预定申请 {row['回单号']} 已提交：场地「{venue_name}」{booking_date}，等待受理",
            "booking": dict(row),
        }


def review_booking(booking_id: Any, *, operator: str = "场地管理员", note: str = "") -> dict[str, Any]:
    """场地管理受理预定：按回执和已有占用判定能否形成正式占用。"""
    with _LOCK:
        booking = _booking_by_id(booking_id)
        if booking is None:
            return {"ok": False, "message": f"预定回单 {booking_id} 不存在"}
        if booking.get("status") == BOOKING_ACTIVE_STATUS:
            return {"ok": False, "message": f"预定回单 {booking.get('回单号')} 已是正式占用", "booking": dict(booking)}
        if booking.get("status") == "已释放":
            return {"ok": False, "message": f"预定回单 {booking.get('回单号')} 已释放，需重新提交", "booking": dict(booking)}

        allowed, reason = _check_booking_capacity(booking)
        now = _now()
        if allowed:
            booking["status"] = BOOKING_ACTIVE_STATUS
            booking["pending"] = False
            booking["abnormal"] = False
            booking["受理人"] = operator
            booking["受理时间"] = now
            booking["占用时间"] = now
            booking["冲突提示"] = ""
            booking["结果说明"] = _text(note) or f"受理通过，场地「{booking.get('场地名称')}」{booking.get('预定日期')} 正式占用"
            notes = _receipt_notes(_text(booking.get("场地名称")), _text(booking.get("预定日期")))
            if notes:
                booking["结果说明"] += "；改场回执核对：" + "；".join(notes)
            return {"ok": True, "message": f"预定回单 {booking.get('回单号')} 已受理，形成正式占用", "booking": dict(booking)}

        booking["status"] = "已驳回"
        booking["pending"] = False
        booking["abnormal"] = True
        booking["受理人"] = operator
        booking["受理时间"] = now
        booking["冲突提示"] = reason
        booking["结果说明"] = _text(note) or reason
        return {"ok": False, "message": f"预定回单 {booking.get('回单号')} 未受理：{reason}", "booking": dict(booking)}


def release_booking(booking_id: Any, *, operator: str = "场地管理员", note: str = "") -> dict[str, Any]:
    with _LOCK:
        booking = _booking_by_id(booking_id)
        if booking is None:
            return {"ok": False, "message": f"预定回单 {booking_id} 不存在"}
        if booking.get("status") == "已释放":
            return {"ok": False, "message": f"预定回单 {booking.get('回单号')} 已释放", "booking": dict(booking)}
        if int(booking.get("关联改场", 0) or 0):
            return {"ok": False, "message": f"预定回单 {booking.get('回单号')} 由改场流程持有，需走改场通知释放", "booking": dict(booking)}
        booking["status"] = "已释放"
        booking["pending"] = False
        booking["释放时间"] = _now()
        booking["受理人"] = booking.get("受理人") or operator
        booking["结果说明"] = _text(note) or "已释放，场地回到可约状态"
        return {"ok": True, "message": f"预定回单 {booking.get('回单号')} 已释放", "booking": dict(booking)}


def booking_actions(booking: dict[str, Any]) -> list[str]:
    status = _text(booking.get("status"))
    if status in (BOOKING_PENDING_STATUS, "已驳回"):
        return ["受理预定", "释放回单"]
    if status == BOOKING_ACTIVE_STATUS:
        return ["释放回单"]
    return []


def occupancy_of(venue: str, date: str) -> dict[str, Any]:
    active = _active_occupancy(venue, date)
    return {
        "场地名称": venue,
        "预定日期": date,
        "是否已占用": active is not None,
        "占用回单": active.get("回单号", "") if active else "",
        "关联赛程": active.get("关联赛程", "") if active else "",
    }


# ═══════════════════════════════════════════════════════════════
# 对外展示视图（供通用资源接口按模块 key 读取）
# ═══════════════════════════════════════════════════════════════
def change_rows() -> list[dict[str, Any]]:
    rows = sorted(_rows(CHANGE_MODULE), key=lambda row: int(row.get("id", 0)), reverse=True)
    views: list[dict[str, Any]] = []
    for row in rows:
        view = change_view(row)
        view["receipt"] = dict(row.get("回执内容") or {})
        view["原场地占用回单号"] = _booking_no(row.get("原预定回单"))
        view["候选场地占用回单号"] = _booking_no(row.get("候选预定回单"))
        view["可执行动作"] = "、".join(view["可用动作"])
        views.append(view)
    return views


def _booking_no(value: Any) -> str:
    row = _booking_by_id(value)
    return _text(row.get("回单号")) if row else ""


def booking_rows() -> list[dict[str, Any]]:
    rows = sorted(_rows(BOOKING_MODULE), key=lambda row: int(row.get("id", 0)), reverse=True)
    views: list[dict[str, Any]] = []
    for row in rows:
        view = dict(row)
        view["可执行动作"] = "、".join(booking_actions(row))
        change = _change_by_id(row.get("关联改场")) if int(row.get("关联改场", 0) or 0) else None
        view["关联改场通知"] = _text(change.get("通知编号")) if change else ""
        view["回单类型"] = "改场原占用" if change and _same_venue(row.get("场地名称"), change.get("原场地")) else (
            "改场候选" if change else "独立预定"
        )
        views.append(view)
    return views


def schedule_change_summary(schedule_id: Any) -> dict[str, Any]:
    schedule = _find("schedule", schedule_id)
    if schedule is None:
        return {}
    latest = latest_change_for_schedule(schedule.get("id"))
    return {
        "赛程单号": str(schedule.get("id")),
        "比赛场地": schedule.get("比赛场地", ""),
        "改场通知": change_view(latest) if latest else None,
        "改场回执": dict(latest.get("回执内容") or {}) if latest else {},
    }


def receipt_rows() -> list[dict[str, Any]]:
    """只列已生成回执的改场单，场地管理和赛程编排共用同一份数据。"""
    rows: list[dict[str, Any]] = []
    for change in sorted(_rows(CHANGE_MODULE), key=lambda row: int(row.get("id", 0)), reverse=True):
        if not _text(change.get("改场回执")):
            continue
        receipt = dict(change.get("回执内容") or {})
        receipt["id"] = change.get("id")
        receipt["status"] = "已生成"
        receipt["pending"] = False
        receipt["abnormal"] = False
        rows.append(receipt)
    return rows


def change_action(entry_id: Any, action: str, *, operator: str = "", note: str = "") -> dict[str, Any]:
    change = _change_by_id(entry_id)
    if change is None:
        return {"ok": False, "message": f"改场通知 {entry_id} 不存在或已归档"}
    with _LOCK:
        return _run_change_action(change, action, operator=operator, note=note)
