from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class DaySchedule(BaseModel):
    active: bool = False
    workout_type: Optional[str] = None
    notes: Optional[str] = None


class Goal(BaseModel):
    goal: str
    target_date: Optional[str] = None
    notes: Optional[str] = None


class UserProfile(BaseModel):
    user_id: str
    weekly_schedule: Dict[str, DaySchedule] = {}
    short_term_goals: List[Goal] = []
    long_term_goals: List[Goal] = []
    step_goal: Optional[int] = Field(default=None, gt=0)
    sleep_goal_hours: Optional[float] = None
    wake_time: Optional[str] = None   # "HH:MM" string
    bedtime: Optional[str] = None     # "HH:MM" string


class UserProfileUpdate(BaseModel):
    weekly_schedule: Optional[Dict[str, DaySchedule]] = None
    short_term_goals: Optional[List[Goal]] = None
    long_term_goals: Optional[List[Goal]] = None
    step_goal: Optional[int] = Field(default=None, gt=0)
    sleep_goal_hours: Optional[float] = None
    wake_time: Optional[str] = None
    bedtime: Optional[str] = None