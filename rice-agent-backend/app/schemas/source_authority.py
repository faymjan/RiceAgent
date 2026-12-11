"""Explicit business/source confirmation; never infer from labels or filenames."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator


class Confirmation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_version: str | None = None
    source_ref: str = Field(min_length=3, max_length=256)
    source_version: str = Field(min_length=1, max_length=128)


class PlantingConfirmation(Confirmation):
    # Existing cultivation web/index.html plantingMethod choices, not aliases.
    business_value: Literal['机插', '直播']


class BandConfirmation(Confirmation):
    asset_hash: str = Field(pattern=r'^[0-9a-f]{64}$')
    roles: dict[Literal['R', 'G', 'RE', 'NIR'], StrictInt]

    @model_validator(mode='after')
    def complete_mapping(self):
        if set(self.roles) != {'R', 'G', 'RE', 'NIR'} or set(self.roles.values()) != {1, 2, 3, 4}:
            raise ValueError('explicit unique R/G/RE/NIR indices 1..4 are required')
        return self


class AuthorityRevocation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_version: str
    reason: str = Field(min_length=3, max_length=256)
