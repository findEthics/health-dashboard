from datetime import date
from unittest.mock import MagicMock, patch, AsyncMock
import pytest
from app.services import assistant_context_builder as c


def test_summary_counts_zero_and_ignores_dates_outside_window():
    rows = [{"metric_date":"2026-11-01","steps_total":999},
            {"metric_date":"2026-11-02","steps_total":0,"sleep_minutes_total":0},
            {"metric_date":"2026-11-08","steps_total":None,"resting_heart_rate_avg":60},
            {"metric_date":"2026-11-09","steps_total":999}]
    s=c._summarize_rows(rows,"2026-11-02","2026-11-08")
    assert s["days_with_data"]==2
    assert s["steps"]["avg"]==0
    assert s["coverage_by_metric"]=={"steps":1,"sleep":1,"resting_hr":1,"weight":0}
    assert s["sleep_hours"]["nightly_stats"]["count"]==1


def test_window_has_exactly_seven_local_calendar_days():
    q=MagicMock()
    q.eq.return_value=q; q.gte.return_value=q; q.lte.return_value=q; q.order.return_value=q
    q.execute.return_value.data=[]
    db=MagicMock();db.table.return_value.select.return_value=q
    with patch.object(c,"_local_today",return_value=date(2026,11,8)):
        s=c._get_summary(db,"u",7,"Europe/Berlin")
    q.gte.assert_called_once_with("metric_date","2026-11-02")
    q.lte.assert_called_once_with("metric_date","2026-11-08")
    assert s["today_is_partial"]


def test_streak_cannot_bridge_missing_calendar_day_and_uses_confirmed_goal():
    rows=[{"metric_date":"2026-11-07","steps_total":5000},
          {"metric_date":"2026-11-05","steps_total":9999}]
    assert c._calendar_streak(rows,date(2026,11,8),4000)["steps_goal_streak_days"]==1
    assert c._calendar_streak(rows,date(2026,11,8),6000)["steps_goal_streak_days"]==0
    assert c._calendar_streak(rows,date(2026,11,8),None)["goal"] is None


@pytest.mark.asyncio
async def test_mcp_context_does_not_retrieve_memories():
    with patch.object(c,"_get_summary",return_value={}), patch.object(c,"_get_last_sleep",return_value=None), patch.object(c,"_get_today",return_value={}), patch.object(c,"_get_user_profile",return_value={}), patch.object(c,"_get_user_memories",new_callable=AsyncMock) as memory:
        out=await c.build_context("u","morning_brief",{"include_memories":False},MagicMock(),"Europe/Berlin")
    memory.assert_not_called()
    assert "user_memories" not in out


def test_no_current_sleep_does_not_become_last_night():
    db=MagicMock()
    db.table.return_value.select.return_value.eq.return_value.eq.return_value.maybe_single.return_value.execute.return_value.data=None
    with patch.object(c,"_local_today",return_value=date(2026,11,8)):
        assert c._get_last_sleep(db,"u","Europe/Berlin") is None


@pytest.mark.parametrize("tz,expected",[("Europe/Berlin","2026-10-25"),("America/Los_Angeles","2026-10-24")])
def test_local_calendar_across_dst(tz,expected):
    from datetime import datetime,timezone
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):
            return datetime(2026,10,25,0,30,tzinfo=timezone.utc).astimezone(tz)
    with patch.object(c,"datetime",Clock):
        assert c._local_today(tz).isoformat()==expected
