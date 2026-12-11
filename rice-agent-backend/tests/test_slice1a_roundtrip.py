"""Called by the frontend test using its real serializer output."""
import json
import os
from pathlib import Path
from app.schemas.agricultural_routing import AgriculturalRoutingRequest, AgriculturalRoutingResponse, RoutingAssetSummary
from app.services.agricultural_tool_routing_service import prepare_route
from app.services.auth_context_service import CurrentUserContext


def test_frontend_serialized_request_backend_response():
    source = Path(os.environ['SLICE1A_REQUEST_FILE'])
    target = Path(os.environ['SLICE1A_RESPONSE_FILE'])
    request = AgriculturalRoutingRequest.model_validate_json(source.read_text(encoding='utf-8'))
    assert request.requested_tool == 'multispectral_fertilization'
    assert request.execution_freshness == 'FRESH_REQUIRED'
    assert request.execution_preference == 'PLAN_ONLY'
    response = prepare_route(request, current_user=CurrentUserContext(user_id='fixture', org_id='fixture-org', role='platform_admin'),
        assets_override=[RoutingAssetSummary(asset_id='rgb', classification='RGB_IMAGE')], persist_trace=False)
    serialized = AgriculturalRoutingResponse.model_validate(response).model_dump_json()
    target.write_text(serialized, encoding='utf-8')
