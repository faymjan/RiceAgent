"""Weather governance accepts references and policies, never credentials."""
from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class WeatherConfirmation(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    expected_version: str | None = Field(default=None, pattern=r'^[a-f0-9]{32}$')
    provider: Literal['visualcrossing']
    credential_ref: Literal['env:VISUAL_CROSSING_API_KEY']
    coordinate_source: Literal['fields.centroid_lat_lon']
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    timezone: Literal['provider_location']
    unit_group: Literal['metric']
    date_policy: Literal['sowing_growth_plus_12_days_v1']
    growth_days: int = Field(strict=True, ge=1, le=365)
    coverage_start: date
    coverage_end: date
    # Bounded identifiers, not free-form URLs/notes or provider payloads.
    source_ref: str = Field(pattern=r'^source:[a-z][a-z0-9._/-]{2,80}$')
    source_version: str = Field(pattern=r'^[a-z][a-z0-9._-]{0,63}$')

    @model_validator(mode='after')
    def coverage_order(self):
        if self.coverage_end < self.coverage_start:
            raise ValueError('weather coverage is reversed')
        return self


class WeatherRevocation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_version: str = Field(pattern=r'^[a-f0-9]{32}$')
    reason: Literal['source_changed', 'credential_revoked', 'permission_revoked', 'incorrect_confirmation']
