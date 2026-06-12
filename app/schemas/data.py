from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class DailyMetricPoint(BaseModel):
    """A single daily data point."""
    date: str
    value: Optional[float] = None


class IntradayPoint(BaseModel):
    """A single intraday data point."""
    time: datetime
    value: float


class OverviewResponse(BaseModel):
    """Response model for overview dashboard."""
    range_days: int
    steps_total: int
    steps_7d_avg: float
    steps_30d_avg: float
    workouts_count: int
    workout_minutes_avg: float
    sleep_7d_avg_hours: float
    resting_hr_latest: Optional[float] = None
    resting_hr_7d_avg: Optional[float] = None
    weight_latest: Optional[float] = None
    weight_change_30d: Optional[float] = None
    body_fat_pct_latest: Optional[float] = None
    bmi_latest: Optional[float] = None
    anomalies: List[dict] = []
    correlations: List[dict] = []


class StepsDailyResponse(BaseModel):
    """Response model for daily steps data."""
    range_days: int
    data: List[DailyMetricPoint]
    rolling_7d: List[DailyMetricPoint]
    rolling_30d: List[DailyMetricPoint]


class StepsIntradayResponse(BaseModel):
    """Response model for intraday steps data."""
    date: str
    data: List[IntradayPoint]
    cumulative: List[IntradayPoint]


class HeartDailyResponse(BaseModel):
    """Response model for daily heart rate data."""
    range_days: int
    resting: List[DailyMetricPoint]
    average: List[DailyMetricPoint]
    maximum: List[DailyMetricPoint]


class HeartIntradayResponse(BaseModel):
    """Response model for intraday heart rate data."""
    date: str
    data: List[IntradayPoint]


class WorkoutsResponse(BaseModel):
    """Response model for workouts data."""
    range_days: int
    sessions: List[dict]
    weekly_load: List[dict]
    type_distribution: List[dict]


class SleepResponse(BaseModel):
    """Response model for sleep data."""
    range_days: int
    sessions: List[dict]
    daily_duration: List[DailyMetricPoint]


class BodyFatPoint(BaseModel):
    """A single daily body fat / BMI data point."""
    date: str
    body_fat_pct: Optional[float] = None
    body_fat_7d_avg: Optional[float] = None
    bmi: Optional[float] = None


class WeightResponse(BaseModel):
    """Response model for weight data."""
    range_days: int
    data: List[DailyMetricPoint]
    rolling_7d: List[DailyMetricPoint]
    body_fat: List[BodyFatPoint] = []


class CorrelationsResponse(BaseModel):
    """Response model for correlations data."""
    range_days: int
    sleep_vs_next_day_steps: List[dict]
    sleep_vs_next_day_rhr: List[dict]
    workout_vs_next_day_rhr: List[dict]
    steps_vs_weight_30d: List[dict]
