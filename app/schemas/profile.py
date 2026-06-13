from pydantic import BaseModel
from typing import Optional, List, Dict, Any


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
    sleep_goal_hours: Optional[float] = None
    wake_time: Optional[str] = None   # "HH:MM" string
    bedtime: Optional[str] = None     # "HH:MM" string


class UserProfileUpdate(BaseModel):
    weekly_schedule: Optional[Dict[str, DaySchedule]] = None
    short_term_goals: Optional[List[Goal]] = None
    long_term_goals: Optional[List[Goal]] = None
    sleep_goal_hours: Optional[float] = None
    wake_time: Optional[str] = None
    bedtime: Optional[str] = None