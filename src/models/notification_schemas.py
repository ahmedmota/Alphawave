"""Notification preference schemas — W13.4."""

from pydantic import BaseModel, EmailStr, field_validator


class NotificationPreferences(BaseModel):
    email_address: EmailStr
    email_enabled: bool = True
    min_conviction_for_alert: float = 0.6
    digest_time_local: str = "07:00"
    timezone: str = "America/New_York"
    webhook_url: str | None = None
    webhook_secret: str | None = None
    webhook_enabled: bool = False

    @field_validator("min_conviction_for_alert")
    @classmethod
    def conviction_range(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("min_conviction_for_alert must be between 0.0 and 1.0")
        return v
