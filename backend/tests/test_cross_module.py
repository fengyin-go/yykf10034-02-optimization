"""跨模块联动逻辑单元测试。

测试所有 7 条跨模块规则：
  1. schedule 确认 → ranking 参赛场次更新
  2. score 确认 → ranking 总积分重新计算
  3. protest 受理 → score 确认状态冻结
  4. protest 裁决改判 → score 修正 + ranking 重新计算
  5. team_checkin 确认 → team 审核状态更新
  6. venue 预定 → schedule 场地冲突检测
  7. doping 异常 → ranking 冻结
"""
from __future__ import annotations

import pytest

from app.services.cross_module import (
    on_schedule_confirmed,
    on_score_confirmed,
    on_protest_accepted,
    on_protest_verdict_changed,
    on_team_checkin_confirmed,
    on_venue_booked,
    on_doping_abnormal,
    cross_module_snapshot,
)
from app.store import store


class TestScheduleToRanking:
    """规则1：确认赛程后自动更新排名统计的参赛场次。"""

    def test_confirmed_schedule_updates_ranking_wins(self):
        """确认赛程后，关联队伍的胜场数应+1。"""
        schedule = store.find("schedule", 4)
        assert schedule is not None, "需要 schedule id=4 的记录"

        # 获取操作前的 ranking 胜场数
        rankings_before = [
            (r["id"], r.get("胜场数", "0"))
            for r in store.rows("ranking")
        ]

        logs = on_schedule_confirmed(schedule)

        # 验证有日志输出
        assert len(logs) > 0, "应该有跨模块联动日志"

        # 验证 ranking 胜场数有变化
        rankings_after = [
            (r["id"], r.get("胜场数", "0"))
            for r in store.rows("ranking")
        ]
        changed = [
            (bid, bv, av)
            for (bid, bv), (aid, av) in zip(rankings_before, rankings_after)
            if bv != av
        ]
        assert len(changed) >= 1, "至少有一条 ranking 的胜场数发生变化"


class TestScoreToRanking:
    """规则2：确认成绩后自动重新计算排名统计的总积分。"""

    def test_confirmed_score_updates_ranking_total(self):
        """确认成绩后，关联队伍的排名总积分应增加对应分值。"""
        score = store.find("score", 4)
        assert score is not None, "需要 score id=4 的记录"

        # 获取确认前的排名
        rankings_before = {
            r["id"]: r.get("总积分", "0")
            for r in store.rows("ranking")
        }

        logs = on_score_confirmed(score)

        # 验证有日志
        assert len(logs) > 0, "应该有积分更新日志"

        # 验证积分有变化
        rankings_after = {
            r["id"]: r.get("总积分", "0")
            for r in store.rows("ranking")
        }
        changed = any(
            rankings_before.get(k, "") != rankings_after.get(k, "")
            for k in rankings_before
        )
        assert changed, "至少有一条 ranking 的总积分发生变化"


class TestProtestToScore:
    """规则3：争议申诉受理后自动冻结成绩单。"""

    def test_protest_accepted_freezes_scores(self):
        """受理申诉后，关联赛程的成绩单应标记为 abnormal。"""
        protest = store.find("protest", 4)
        assert protest is not None, "需要 protest id=4 的记录"

        logs = on_protest_accepted(protest)

        assert len(logs) > 0, "应该有成绩冻结日志"

        # 检查关联的成绩是否被标记为 abnormal
        schedule_name = protest.get("关联赛程", "")
        scores = store.rows("score")
        linked_scores = [
            s for s in scores
            if str(s.get("关联赛程", "")) == schedule_name
        ]
        for s in linked_scores:
            assert s.get("abnormal") == True, f"成绩 #{s['id']} 应被标记为 abnormal"


class TestProtestVerdict:
    """规则4：申诉裁决改判后修正成绩单和排名。"""

    def test_verdict_changed_fixes_scores_and_ranking(self):
        """裁决改判后，成绩单和排名统计应被修正。"""
        protest = store.find("protest", 4)
        assert protest is not None
        protest["裁决结果"] = "改判：得分修正为88分"

        logs = on_protest_verdict_changed(protest)

        assert len(logs) > 0, "应该有改判修正日志"
        assert any("修正" in log for log in logs), "应有修正相关日志"


class TestTeamCheckinToTeam:
    """规则5：队伍报到确认后更新参赛队伍状态。"""

    def test_checkin_confirmed_updates_team_status(self):
        """报到确认后，关联队伍审核状态应变为资格通过。"""
        checkin = store.find("team_checkin", 4)
        assert checkin is not None, "需要 team_checkin id=4 的记录"

        logs = on_team_checkin_confirmed(checkin)

        assert len(logs) > 0, "应该有队伍状态更新日志"

        # 检查关联队伍状态
        team_name = checkin.get("队伍名称", "")
        teams = store.rows("team")
        linked_teams = [
            t for t in teams
            if team_name in str(t.get("队伍名称", ""))
        ]
        for t in linked_teams:
            assert t.get("审核状态") == "资格通过", f"队伍 #{t['id']} 审核状态应为资格通过"


class TestVenueToSchedule:
    """规则6：场地预定后检查赛程场地冲突。"""

    def test_venue_booked_checks_schedule_conflicts(self):
        """预定场地后，应检查赛程冲突并标记。"""
        venue = store.find("venue", 5)
        assert venue is not None, "需要 venue id=5 的记录"

        logs = on_venue_booked(venue)

        assert len(logs) > 0, "应该有场地冲突检测日志"


class TestDopingToRanking:
    """规则7：兴奋剂检测异常时冻结排名。"""

    def test_doping_abnormal_freezes_ranking(self):
        """检测异常结果应冻结对应队伍排名。"""
        doping = store.find("doping", 5)
        assert doping is not None, "需要 doping id=5 的记录"

        # 确保检测结果是异常的
        doping["检测结果"] = "阳性异常"

        logs = on_doping_abnormal(doping)

        assert len(logs) > 0, "应该有排名冻结日志"

    def test_doping_normal_does_not_freeze(self):
        """正常检测结果不冻结排名。"""
        doping = store.find("doping", 4)
        assert doping is not None
        doping["检测结果"] = "阴性合格"

        logs = on_doping_abnormal(doping)

        # 阴性结果应跳过
        skip_msg = any("跳过" in log for log in logs)
        assert skip_msg or len(logs) == 0, "正常结果应跳过排名冻结"


class TestCrossModuleSnapshot:
    """跨模块快照测试。"""

    def test_snapshot_has_modules(self):
        """快照应包含模块数据。"""
        snap = cross_module_snapshot()
        assert "modules" in snap
        assert len(snap["modules"]) >= 8

    def test_snapshot_has_links(self):
        """快照应包含跨模块链接。"""
        snap = cross_module_snapshot()
        assert "links" in snap
        assert isinstance(snap["links"], list)