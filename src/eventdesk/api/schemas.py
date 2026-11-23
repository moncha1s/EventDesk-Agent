"""Pydantic request/response models for the WS1 REST API (docs/CONTRACTS.md)."""

from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from eventdesk.domain.checkin import WindowState, default_window


class Profile(BaseModel):
    id: str
    full_name: str
    email: str
    role: Literal["member", "officer"]


class Resource(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    url: str = Field(min_length=1, max_length=2000)


class Event(BaseModel):
    id: str
    title: str
    description: str
    location: str
    starts_at: datetime
    ends_at: datetime
    checkin_opens_at: datetime
    checkin_closes_at: datetime
    status: Literal["scheduled", "completed", "cancelled"]
    resources: list[Resource]
    checkin_url: str
    attendee_count: int


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    location: str = ""
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    checkin_opens_at: AwareDatetime | None = None
    checkin_closes_at: AwareDatetime | None = None
    resources: list[Resource] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_times(self) -> "EventCreate":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        opens, closes = default_window(self.starts_at)
        self.checkin_opens_at = self.checkin_opens_at or opens
        self.checkin_closes_at = self.checkin_closes_at or closes
        if self.checkin_closes_at <= self.checkin_opens_at:
            raise ValueError("checkin_closes_at must be after checkin_opens_at")
        return self


class Attendee(BaseModel):
    profile_id: str
    full_name: str
    first_checked_in_at: datetime


class EventDetail(Event):
    attendees: list[Attendee]
    submissions: int
    duplicates: int
    unresolved: int


class CheckinInfo(BaseModel):
    event_title: str
    starts_at: datetime
    location: str
    window: WindowState


class CheckinResult(BaseModel):
    status: Literal["checked_in", "already_checked_in"]
    event_title: str
    checked_in_at: datetime


class MemberSummary(BaseModel):
    id: str
    full_name: str
    email: str
    events_attended: int
    last_attended_at: datetime | None


class HistoryEvent(BaseModel):
    event_id: str
    title: str
    starts_at: datetime
    checked_in_at: datetime


class AttendanceHistory(BaseModel):
    profile: Profile
    events: list[HistoryEvent]


class MonthAttendance(BaseModel):
    month: str  # YYYY-MM
    attendees: int


class DashboardSummary(BaseModel):
    events_this_month: int
    unique_attendees_this_month: int
    repeat_attendee_rate: float
    pending_approvals: int
    attendance_by_month: list[MonthAttendance]


class CalendarEvent(BaseModel):
    id: str
    title: str
    starts_at: datetime
    ends_at: datetime
    location: str
    description: str
    html_link: str | None


ProposalStatus = Literal["pending", "approved", "rejected", "sent", "failed", "unknown"]


class Delivery(BaseModel):
    status: Literal["sent", "failed", "unknown"]
    provider_ref: str | None
    error: str | None


class Proposal(BaseModel):
    id: str
    run_id: str | None
    event_id: str | None
    kind: Literal["slack_post"]
    channel_id: str
    body: str
    payload_sha256: str
    status: ProposalStatus
    approved_by: str | None
    approved_at: datetime | None
    created_at: datetime
    delivery: Delivery | None


class ApproveRequest(BaseModel):
    payload_sha256: str = Field(min_length=64, max_length=64)


class ReviseRequest(BaseModel):
    body: str = Field(min_length=1, max_length=3000)
