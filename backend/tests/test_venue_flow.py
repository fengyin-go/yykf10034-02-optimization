"""改场回执与预定回单的验收测试：用一场已确认使用东馆的比赛走完整条链路。"""
from __future__ import annotations

import threading

import pytest

from app.services import venue_flow
from app.store import store


@pytest.fixture()
def east_match() -> dict[str, object]:
    """现场造一场已确认使用东馆的比赛，避免示例数据互相干扰。"""
    for module in (venue_flow.CHANGE_MODULE, venue_flow.BOOKING_MODULE):
        store._tables[module] = [
            row for row in store.rows(module)
            if str(row.get("赛程单号", "")) != "101"
            and str(row.get("关联赛程", "")) != "101"
            and str(row.get("场地名称", "")) not in ("东馆", "西馆")
            and str(row.get("原场地", "")) not in ("东馆", "西馆")
            and str(row.get("候选场地", "")) not in ("东馆", "西馆")
        ]
    store._tables["schedule"] = [
        row for row in store.rows("schedule") if int(row.get("id", 0)) != 101]
    store._tables["venue"] = [
        row for row in store.rows("venue") if int(row.get("id", 0)) not in (101, 102)]
    store.rows("schedule").append({
        "id": 101,
        "status": "已确认",
        "pending": False,
        "abnormal": False,
        "关联赛事": "验收赛事",
        "轮次": "验收轮",
        "比赛日期": "2026-11-20",
        "比赛场地": "东馆",
        "对阵双方": "验收甲队 vs 验收乙队",
        "裁判人员": "验收裁判",
        "赛程状态": "已确认",
        "备注说明": "验收用赛程",
    })
    store.rows("venue").append({
        "id": 101,
        "status": "可用",
        "pending": False,
        "abnormal": False,
        "场地名称": "东馆",
        "场地类型": "室内",
        "容纳人数": "800",
        "场地位置": "东区",
        "当前状态": "可用",
        "预定日期": "2026-11-20",
        "维护情况": "良好",
        "备注说明": "验收用东馆",
    })
    store.rows("venue").append({
        "id": 102,
        "status": "可用",
        "pending": False,
        "abnormal": False,
        "场地名称": "西馆",
        "场地类型": "室内",
        "容纳人数": "900",
        "场地位置": "西区",
        "当前状态": "可用",
        "预定日期": "2026-11-20",
        "维护情况": "良好",
        "备注说明": "验收用西馆",
    })
    return {"schedule_id": 101, "date": "2026-11-20"}


def test_change_keeps_original_until_explicit_result(east_match):
    """改场没有明确结果前，原场地占用不能释放，对外赛程仍是东馆。"""
    created = venue_flow.create_change(101, "西馆", operator="赛事经理")
    assert created["ok"], created
    change_id = created["change"]["id"]

    review = venue_flow.change_action(change_id, "受理", operator="裁判甲")
    assert review["ok"], review
    assert review["change"]["status"] == "办理中"

    # 原馆回单还在占用，候选馆只是申请。
    assert venue_flow.occupancy_of("东馆", "2026-11-20")["是否已占用"] is True
    assert venue_flow.occupancy_of("西馆", "2026-11-20")["是否已占用"] is False

    # 对外赛程仍是东馆；重新打开时能看到原通知的办理状态。
    view = venue_flow.schedule_view(101)
    assert view["比赛场地"] == "东馆"
    assert view["原通知办理状态"] == "办理中"
    assert view["改场通知"]["可用动作"] == ["继续办理", "中止办理", "完成改场", "取消改场"]


def test_interrupted_change_can_be_reopened_and_resumed(east_match):
    """办到一半中止后，能从赛程重新打开原通知继续原动作。"""
    created = venue_flow.create_change(101, "西馆")
    change_id = created["change"]["id"]
    venue_flow.change_action(change_id, "受理", operator="裁判甲")

    stopped = venue_flow.change_action(change_id, "中止办理", operator="裁判甲")
    assert stopped["ok"], stopped
    assert stopped["change"]["status"] == "已中止"
    assert "重新打开" in stopped["change"]["可用动作"]

    # 中止期间原馆仍占用、候选馆仍预留。
    assert venue_flow.occupancy_of("东馆", "2026-11-20")["是否已占用"] is True
    resumed = venue_flow.change_action(change_id, "重新打开", operator="裁判甲")
    assert resumed["ok"], resumed
    assert resumed["change"]["status"] == "办理中"

    done = venue_flow.change_action(change_id, "完成改场", operator="裁判甲")
    assert done["ok"], done
    assert done["receipt"]["对外生效场地"] == "西馆"
    assert venue_flow.schedule_view(101)["比赛场地"] == "西馆"


def test_concurrent_confirmation_only_one_occupies(east_match):
    """两场同时提交确认：西馆同一天只允许一张回单形成正式占用。"""
    east = venue_flow.create_change(101, "西馆", operator="赛事经理")
    change_id = east["change"]["id"]

    first = venue_flow.submit_booking(
        venue="西馆", date="2026-11-20", event="另一场比赛",
        teams="丙队 vs 丁队", purpose="另一场比赛占用", operator="场地管理员")
    second = venue_flow.submit_booking(
        venue="西馆", date="2026-11-20", event="第三场比赛",
        teams="戊队 vs 己队", purpose="第三场比赛占用", operator="场地管理员")
    assert first["ok"] and second["ok"]

    results: list[dict[str, object]] = []

    def confirm(booking_id: int) -> None:
        results.append(venue_flow.review_booking(booking_id, operator="场地管理员"))

    threads = [
        threading.Thread(target=confirm, args=(first["booking"]["id"],)),
        threading.Thread(target=confirm, args=(second["booking"]["id"],)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    active = [
        row for row in store.rows(venue_flow.BOOKING_MODULE)
        if row.get("场地名称") == "西馆"
        and row.get("status") == venue_flow.BOOKING_ACTIVE_STATUS
        and int(row.get("关联改场", 0) or 0) != change_id
    ]
    assert len(active) == 1, "同场地同日期只允许一张回单形成正式占用"
    assert sum(1 for item in results if item["ok"]) == 1


def test_receipt_controls_followup_bookings(east_match):
    """改场完成后按回执判定：东馆可约，西馆不可约。"""
    created = venue_flow.create_change(101, "西馆")
    change_id = created["change"]["id"]
    venue_flow.change_action(change_id, "受理")
    done = venue_flow.change_action(change_id, "完成改场")
    assert done["ok"]

    receipt = venue_flow.latest_receipt_for_schedule(101)
    assert receipt["改场结果"] == "改到候选场地"
    assert receipt["对外生效场地"] == "西馆"
    assert receipt["原场地释放时间"]

    east_apply = venue_flow.submit_booking(
        venue="东馆", date="2026-11-20", event="后续比赛", purpose="后续比赛占用")
    east_review = venue_flow.review_booking(east_apply["booking"]["id"])
    assert east_review["ok"], east_review

    west_apply = venue_flow.submit_booking(
        venue="西馆", date="2026-11-20", event="另一场后续比赛", purpose="另一场后续比赛占用")
    west_review = venue_flow.review_booking(west_apply["booking"]["id"])
    assert not west_review["ok"]
    assert "西馆" in west_review["message"]


def test_cancelled_change_keeps_original_venue(east_match):
    """改场取消时原馆继续对外生效，不释放给其他比赛。"""
    created = venue_flow.create_change(101, "西馆")
    change_id = created["change"]["id"]
    venue_flow.change_action(change_id, "受理")
    cancelled = venue_flow.change_action(change_id, "取消改场")
    assert cancelled["ok"], cancelled
    assert cancelled["receipt"]["对外生效场地"] == "东馆"
    assert venue_flow.schedule_view(101)["比赛场地"] == "东馆"

    other = venue_flow.submit_booking(
        venue="东馆", date="2026-11-20", event="其他比赛", purpose="想约东馆")
    review = venue_flow.review_booking(other["booking"]["id"])
    assert not review["ok"]
    assert "原馆" in review["message"] or "东馆" in review["message"]


def test_change_cannot_complete_when_candidate_lost_race(east_match):
    """候选馆先被别的比赛正式占用时，改场办不完，原馆继续保留。"""
    created = venue_flow.create_change(101, "西馆")
    change_id = created["change"]["id"]
    venue_flow.change_action(change_id, "受理")

    rival = venue_flow.submit_booking(
        venue="西馆", date="2026-11-20", event="竞争比赛", purpose="先一步占用西馆")
    assert venue_flow.review_booking(rival["booking"]["id"])["ok"]

    done = venue_flow.change_action(change_id, "完成改场")
    assert not done["ok"]
    assert "西馆" in done["message"]
    view = venue_flow.change_view(store.find(venue_flow.CHANGE_MODULE, change_id))
    assert view["status"] == "办理中"
    # 原馆没有释放，对外赛程仍是东馆。
    assert venue_flow.occupancy_of("东馆", "2026-11-20")["是否已占用"] is True
    assert venue_flow.schedule_view(101)["比赛场地"] == "东馆"


def test_acceptance_flow_returns_verifiable_receipts(east_match):
    """验收链路：东馆→西馆改场 + 另一场竞争西馆，双方场地结果与回单可核对。"""
    created = venue_flow.create_change(101, "西馆", operator="赛事经理")
    change_id = created["change"]["id"]
    original_booking_id = int(created["change"]["原预定回单"])
    venue_flow.change_action(change_id, "受理", operator="裁判甲")

    # 另一场在西馆提交预定并先形成占用。
    rival = venue_flow.submit_booking(
        venue="西馆", date="2026-11-20", event="竞争赛事",
        teams="丙队 vs 丁队", purpose="竞争西馆", operator="场地管理员")
    rival_review = venue_flow.review_booking(rival["booking"]["id"], operator="场地管理员")
    assert rival_review["ok"]
    assert rival_review["booking"]["status"] == "占用"

    # 改场无法完成，原馆保持占用。
    blocked = venue_flow.change_action(change_id, "完成改场", operator="裁判甲")
    assert not blocked["ok"]
    assert venue_flow.occupancy_of("东馆", "2026-11-20")["是否已占用"] is True
    assert venue_flow.schedule_view(101)["比赛场地"] == "东馆"

    # 改场取消后拿到回执：维持东馆，候选西馆申请作废；从回执能查到东馆未释放。
    cancelled = venue_flow.change_action(change_id, "取消改场", operator="裁判甲")
    assert cancelled["ok"]
    receipt = cancelled["receipt"]
    assert receipt["改场结果"] == "维持原场地"
    assert receipt["对外生效场地"] == "东馆"
    assert receipt["原场地释放时间"] == ""
    assert receipt["原场地可否再约"].startswith("不可以")
    assert receipt["候选场地占用回单"]

    # 两张预定回单：东馆原占用仍在，西馆是竞争比赛占用。
    original_booking = venue_flow._booking_by_id(original_booking_id)
    rival_booking = venue_flow._booking_by_id(rival["booking"]["id"])
    assert original_booking["status"] == "占用"
    assert rival_booking["status"] == "占用"
    assert original_booking["回单号"] in receipt["原场地占用回单"]
    assert rival_booking["回单号"] not in receipt["候选场地占用回单"]

    # 东馆此时不能约给其他比赛；西馆也不能。
    east_try = venue_flow.submit_booking(venue="东馆", date="2026-11-20", purpose="想约东馆")
    assert not venue_flow.review_booking(east_try["booking"]["id"])["ok"]

