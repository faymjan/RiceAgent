from __future__ import annotations

from fastapi import APIRouter, Depends
from app.services.formal_submission_guard import require_formal_submission

from app.schemas.agent_algorithm_tools import (
    AgentAlgorithmCreateTaskRequest,
    AgentAlgorithmCreateTaskResponse,
    AgentAlgorithmRecommendRequest,
    AgentAlgorithmTaskListResponse,
    AgentAlgorithmTaskState,
    AgentAlgorithmToolRecommendation,
)
from app.schemas.agricultural_routing import (
    AgriculturalRoutingRequest,
    AgriculturalRoutingResponse,
    AgriculturalRoutingTraceList,
)
from app.services import (
    agent_algorithm_tool_service,
    agricultural_tool_routing_service,
    algorithm_service,
    auth_context_service,
    authorization_service,
    cultivation_contract_service,
)
from app.schemas.algorithms import AlgorithmHealthResponse
from app.schemas.cultivation_contract import (
    CultivationBatchState,
    CultivationSamplingBindingResponse,
    CultivationSamplingBindingUpsert,
    CultivationSamplingOptionsResponse,
)
router = APIRouter(prefix="/agent/algorithm-tools")

from app.schemas.source_authority import PlantingConfirmation, BandConfirmation, AuthorityRevocation
from app.services import source_authority_service


@router.get('/authority/{kind}/{resource_id}')
def get_source_authority(kind: str, resource_id: str,
    current_user=Depends(auth_context_service.get_current_user_context)):
    return source_authority_service.view(kind, resource_id, current_user)


@router.put('/authority/planting/{resource_id}')
def confirm_planting_authority(resource_id: str, payload: PlantingConfirmation,
    current_user=Depends(auth_context_service.get_current_user_context)):
    return source_authority_service.confirm('planting', resource_id, payload, current_user)


@router.put('/authority/m3m/{resource_id}')
def confirm_band_authority(resource_id: str, payload: BandConfirmation,
    current_user=Depends(auth_context_service.get_current_user_context)):
    return source_authority_service.confirm('m3m', resource_id, payload, current_user)


@router.post('/authority/{kind}/{resource_id}/revoke')
def revoke_source_authority(kind: str, resource_id: str, payload: AuthorityRevocation,
    current_user=Depends(auth_context_service.get_current_user_context)):
    return source_authority_service.revoke(kind, resource_id, payload, current_user)

from app.schemas.algorithm_submission import SubmissionEnvelope, SubmissionOutcome
from app.schemas.weather_authority import WeatherConfirmation, WeatherRevocation
from app.services import weather_authority_service


@router.get('/weather-authority/{season_id}/{field_id}')
def get_weather_authority(season_id: str, field_id: str,
    current_user=Depends(auth_context_service.get_current_user_context)):
    return weather_authority_service.view(season_id, field_id, current_user)


@router.put('/weather-authority/{season_id}/{field_id}')
def put_weather_authority(season_id: str, field_id: str, payload: WeatherConfirmation,
    current_user=Depends(auth_context_service.get_current_user_context)):
    return weather_authority_service.confirm(season_id, field_id, payload, current_user)


@router.post('/weather-authority/{season_id}/{field_id}/revoke')
def revoke_weather_authority(season_id: str, field_id: str, payload: WeatherRevocation,
    current_user=Depends(auth_context_service.get_current_user_context)):
    return weather_authority_service.revoke(season_id, field_id, payload, current_user)

from app.services.production_submission_ports import ProductionSubmissionPorts, qualify
from app.services import algorithm_submission_service

@router.post('/submission-qualification')
def qualify_submission(payload: SubmissionEnvelope, current_user=Depends(auth_context_service.get_current_user_context)):
    return qualify(payload, current_user)

@router.post('/submissions', response_model=SubmissionOutcome)
def submit_algorithm(payload: SubmissionEnvelope, current_user=Depends(auth_context_service.get_current_user_context)):
    return algorithm_submission_service.submit(payload, current_user=current_user, ports=ProductionSubmissionPorts(current_user))


@router.get("/health", response_model=AlgorithmHealthResponse)
def agent_algorithm_tool_health(
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmHealthResponse:
    """Read-only health for roles allowed to open Expert Mode tools."""
    authorization_service.require_farm_management(current_user)
    return algorithm_service.get_algorithms_health()


@router.post("/route", response_model=AgriculturalRoutingResponse)
def route_agricultural_algorithm_tools(
    payload: AgriculturalRoutingRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AgriculturalRoutingResponse:
    return agricultural_tool_routing_service.execute_route(payload, current_user=current_user, submission_ports=ProductionSubmissionPorts(current_user))


@router.get("/routing-traces", response_model=AgriculturalRoutingTraceList)
def list_agricultural_routing_traces(
    limit: int = 50,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AgriculturalRoutingTraceList:
    return agricultural_tool_routing_service.list_traces(current_user=current_user, limit=min(max(limit, 1), 100))


@router.post("/recommend", response_model=AgentAlgorithmToolRecommendation)
def recommend_agent_algorithm_tool(
    payload: AgentAlgorithmRecommendRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AgentAlgorithmToolRecommendation:
    return agent_algorithm_tool_service.recommend_algorithm_tool(
        payload,
        current_user=current_user,
    )


@router.post("/create-task", dependencies=[Depends(require_formal_submission)], response_model=AgentAlgorithmCreateTaskResponse)
def create_agent_algorithm_task(
    payload: AgentAlgorithmCreateTaskRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AgentAlgorithmCreateTaskResponse:
    return agent_algorithm_tool_service.create_algorithm_task(
        payload,
        current_user=current_user,
    )


@router.get(
    "/cultivation/sampling-options",
    response_model=CultivationSamplingOptionsResponse,
)
def get_cultivation_sampling_options(
    farm_id: str,
    field_id: str,
    season_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> CultivationSamplingOptionsResponse:
    authorization_service.require_farm_management(current_user)
    return cultivation_contract_service.get_sampling_options(
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        current_user=current_user,
    )


@router.put(
    "/cultivation/sampling-bindings/{field_id}",
    response_model=CultivationSamplingBindingResponse,
)
def put_cultivation_sampling_binding(
    field_id: str,
    payload: CultivationSamplingBindingUpsert,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> CultivationSamplingBindingResponse:
    authorization_service.require_farm_management(current_user)
    return cultivation_contract_service.upsert_sampling_binding(
        field_id,
        payload,
        current_user=current_user,
    )


@router.get(
    "/cultivation/batches/{batch_id}",
    response_model=CultivationBatchState,
)
def get_cultivation_batch(
    batch_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> CultivationBatchState:
    authorization_service.require_farm_management(current_user)
    return cultivation_contract_service.get_cultivation_batch(
        batch_id,
        current_user=current_user,
    )


@router.get("/tasks", response_model=AgentAlgorithmTaskListResponse)
def list_agent_algorithm_tasks(
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    limit: int = 20,
    offset: int = 0,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AgentAlgorithmTaskListResponse:
    return agent_algorithm_tool_service.list_agent_algorithm_tasks(
        current_user=current_user,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        limit=limit,
        offset=offset,
    )


@router.get("/tasks/{task_id}", response_model=AgentAlgorithmTaskState)
def get_agent_algorithm_task(
    task_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AgentAlgorithmTaskState:
    return agent_algorithm_tool_service.get_agent_algorithm_task(
        task_id,
        current_user=current_user,
    )


@router.post('/satellite/assets/{asset_id}/prepare')
def prepare_satellite_asset(asset_id: str, refresh: bool=False, current_user=Depends(auth_context_service.get_current_user_context)):
    from app.services import satellite_workflow_service
    return satellite_workflow_service.prepare_asset(asset_id,current_user,refresh=refresh)


@router.get('/satellite/assets/{asset_id}/preview')
def satellite_asset_preview(asset_id: str, current_user=Depends(auth_context_service.get_current_user_context)):
    from fastapi import Response
    from app.services import satellite_workflow_service
    return Response(satellite_workflow_service.preview_asset(asset_id,current_user),media_type='image/jpeg')


@router.post('/satellite/scenes')
def satellite_scenes(payload: SubmissionEnvelope, current_user=Depends(auth_context_service.get_current_user_context)):
    from app.services import satellite_workflow_service
    return satellite_workflow_service.search_scenes(payload,current_user)


@router.get('/satellite/results/{task_id}/map')
def satellite_result_map(task_id: str,current_user=Depends(auth_context_service.get_current_user_context)):
    from app.services import satellite_workflow_service
    return satellite_workflow_service.result_map(task_id,current_user)


@router.get('/satellite/results/{task_id}/map.png')
def satellite_result_map_image(task_id: str,current_user=Depends(auth_context_service.get_current_user_context)):
    from fastapi import Response
    from app.services import satellite_workflow_service
    return Response(satellite_workflow_service.result_map(task_id,current_user,image=True),media_type='image/png')
