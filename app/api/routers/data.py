from fastapi import APIRouter, Depends, Query
from app.api.deps import get_current_user
from app.schemas.data import (
    OverviewResponse,
    StepsDailyResponse,
    StepsIntradayResponse,
    HeartDailyResponse,
    HeartIntradayResponse,
    WorkoutsResponse,
    SleepResponse,
    WeightResponse,
    CorrelationsResponse,
)

router = APIRouter(prefix="/api", tags=["data"])


def _parse_range(range_str: str) -> int:
    """Parse range parameter to number of days."""
    mapping = {
        "7d": 7,
        "30d": 30,
        "90d": 90,
        "180d": 180,
        "365d": 365,
        "all": 365
    }
    return mapping.get(range_str, 30)


@router.get("/overview", response_model=OverviewResponse)
async def get_overview(range: str = Query("30d"), user: dict = Depends(get_current_user)):
    """Get health overview dashboard data."""
    days = _parse_range(range)
    return OverviewResponse(
        range_days=days,
        steps_total=0,
        steps_7d_avg=0,
        steps_30d_avg=0,
        workouts_count=0,
        workout_minutes_avg=0,
        sleep_7d_avg_hours=0,
        anomalies=[],
        correlations=[]
    )


@router.get("/steps/daily", response_model=StepsDailyResponse)
async def get_steps_daily(range: str = Query("365d"), user: dict = Depends(get_current_user)):
    """Get daily steps data."""
    return StepsDailyResponse(
        range_days=_parse_range(range),
        data=[],
        rolling_7d=[],
        rolling_30d=[]
    )


@router.get("/steps/intraday", response_model=StepsIntradayResponse)
async def get_steps_intraday(date: str = Query(...), user: dict = Depends(get_current_user)):
    """Get intraday steps data for a specific date."""
    return StepsIntradayResponse(date=date, data=[], cumulative=[])


@router.get("/workouts", response_model=WorkoutsResponse)
async def get_workouts(range: str = Query("365d"), user: dict = Depends(get_current_user)):
    """Get workouts data."""
    return WorkoutsResponse(
        range_days=_parse_range(range),
        sessions=[],
        weekly_load=[],
        type_distribution=[]
    )


@router.get("/sleep", response_model=SleepResponse)
async def get_sleep(range: str = Query("365d"), user: dict = Depends(get_current_user)):
    """Get sleep data."""
    return SleepResponse(
        range_days=_parse_range(range),
        sessions=[],
        daily_duration=[]
    )


@router.get("/heart/daily", response_model=HeartDailyResponse)
async def get_heart_daily(range: str = Query("365d"), user: dict = Depends(get_current_user)):
    """Get daily heart rate data."""
    return HeartDailyResponse(
        range_days=_parse_range(range),
        resting=[],
        average=[],
        maximum=[]
    )


@router.get("/heart/intraday", response_model=HeartIntradayResponse)
async def get_heart_intraday(date: str = Query(...), user: dict = Depends(get_current_user)):
    """Get intraday heart rate data for a specific date."""
    return HeartIntradayResponse(date=date, data=[])


@router.get("/weight", response_model=WeightResponse)
async def get_weight(range: str = Query("365d"), user: dict = Depends(get_current_user)):
    """Get weight data."""
    return WeightResponse(
        range_days=_parse_range(range),
        data=[],
        rolling_7d=[]
    )


@router.get("/correlations", response_model=CorrelationsResponse)
async def get_correlations(range: str = Query("90d"), user: dict = Depends(get_current_user)):
    """Get correlations between health metrics."""
    return CorrelationsResponse(
        range_days=_parse_range(range),
        sleep_vs_next_day_steps=[],
        sleep_vs_next_day_rhr=[],
        workout_vs_next_day_rhr=[],
        steps_vs_weight_30d=[]
    )
