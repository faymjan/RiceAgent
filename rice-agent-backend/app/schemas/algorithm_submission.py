"""Slice 1A wire contract. References express intent, never verified facts."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.schemas.cultivation_contract import CultivationExecutionInputs, CultivationFieldSelection

ToolKey = Literal['rgb_fertilization', 'multispectral_fertilization', 'satellite_fertilization', 'cultivation', 'phenology']
ExecutionFreshness = Literal['REUSE_ALLOWED', 'FRESH_REQUIRED']
InputMode = Literal['rgb_single', 'rgb_bands', 'm3m_multiband', 'm3m_bands', 'satellite_auto_stac', 'satellite_upload', 'satellite_background', 'cultivation_single', 'cultivation_batch', 'phenology_sync', 'phenology_async']
MODE_TOOL = {
    'rgb_single': 'rgb_fertilization', 'rgb_bands': 'rgb_fertilization',
    'm3m_multiband': 'multispectral_fertilization', 'm3m_bands': 'multispectral_fertilization',
    'satellite_auto_stac': 'satellite_fertilization', 'satellite_upload': 'satellite_fertilization',
    'satellite_background': 'satellite_fertilization',
    'cultivation_single': 'cultivation', 'cultivation_batch': 'cultivation',
    'phenology_sync': 'phenology', 'phenology_async': 'phenology',
}

class StrictContract(BaseModel):
    model_config = ConfigDict(extra='forbid')

class AssetRole(StrictContract):
    asset_id: str = Field(min_length=1, max_length=128, pattern=r'^[\w.-]+$')
    role: Literal['image', 'red', 'green', 'blue', 'rededge', 'nir', 'boundary']

class SubmissionScope(StrictContract):
    farm_id: str | None = None
    season_id: str | None = None
    fields: list[CultivationFieldSelection] = Field(default_factory=list, max_length=100)
    aoi_ref: str | None = None
    # Proposed geometry still requires an authorized resolver at submission.
    geometry: dict[str, Any] | None = None

class SubmissionEnvelope(StrictContract):
    contract_version: Literal['1.0'] = '1.0'
    tool: ToolKey
    mode: InputMode
    request_id: str = Field(min_length=1, max_length=128)
    idempotency_key: str = Field(min_length=1, max_length=128)
    execution_freshness: ExecutionFreshness = 'REUSE_ALLOWED'
    assets: list[AssetRole] = Field(default_factory=list, max_length=8)
    asset_group_ref: str | None = None
    scope: SubmissionScope = Field(default_factory=SubmissionScope)
    parameters: dict[str, Any] = Field(default_factory=dict)
    parameter_source_ref: str | None = None
    expected_input_fingerprint: str | None = None
    previous_result_id: str | None = None
    upstream_result_ids: list[str] = Field(default_factory=list)
    cultivation_inputs: CultivationExecutionInputs | None = None

    @model_validator(mode='after')
    def compatible_mode(self):
        if MODE_TOOL[self.mode] != self.tool:
            raise ValueError('tool and input mode conflict')
        roles = [asset.role for asset in self.assets]
        if len(set(roles)) != len(roles):
            raise ValueError('duplicate file role')
        asset_ids = [asset.asset_id for asset in self.assets]
        if len(set(asset_ids)) != len(asset_ids):
            raise ValueError('one asset cannot impersonate multiple files')
        fields = [item.field_id for item in self.scope.fields]
        if len(fields) != len(set(fields)):
            raise ValueError('duplicate field')
        return self

class ModeLifecycle(StrictContract):
    mode: InputMode
    native_supported: bool = True
    consumer_wiring: Literal['CONTROLLED', 'PENDING_WRAPPER', 'INTERNAL_ONLY']
    execution_type: Literal['synchronous', 'asynchronous']
    runtime_status: Literal['UNKNOWN'] = 'UNKNOWN'
    cancel_supported: bool
    available_actions: list[str] = Field(default_factory=list)

def mode_lifecycle(mode: InputMode, status: str | None = None) -> ModeLifecycle:
    sync = mode in {'satellite_auto_stac', 'satellite_upload', 'phenology_sync'}
    wiring = 'INTERNAL_ONLY' if mode in {'satellite_background', 'phenology_sync'} else 'CONTROLLED' if mode.startswith(('cultivation_', 'phenology_')) or mode in {'rgb_single', 'm3m_multiband', 'satellite_auto_stac', 'satellite_upload'} else 'PENDING_WRAPPER'
    actions = ['read_status'] if status else []
    if not sync and status in {'queued', 'accepted', 'running', 'waiting_for_algorithm'}:
        actions.append('request_cancel')
    if status == 'failed':
        actions.append('retry_new_execution')
    return ModeLifecycle(mode=mode, consumer_wiring=wiring, execution_type='synchronous' if sync else 'asynchronous', cancel_supported=not sync, available_actions=actions)

class SubmissionOutcome(StrictContract):
    request_id: str
    status: Literal['blocked', 'accepted', 'running', 'success', 'failed', 'partial_success', 'outcome_unconfirmed', 'reused', 'cancellation_requested', 'cancelled']
    submitted: bool = False
    reason_codes: list[str] = Field(default_factory=list)
    input_fingerprint: str | None = None
    scope: dict[str, Any] = Field(default_factory=dict)
    source_versions: dict[str, Any] = Field(default_factory=dict)
    task_id: str | None = None
    external_task_id: str | None = None
    result_id: str | None = None
    lifecycle: ModeLifecycle
    child_tasks: list[dict[str, Any]] = Field(default_factory=list)
