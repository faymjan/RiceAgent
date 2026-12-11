from __future__ import annotations

from fastapi import APIRouter, Depends

from app.schemas.algorithm_result_ingestion import (
    AlgorithmResultIngestionResponse,
    AlgorithmResultSummaryIn,
)
from app.schemas.algorithm_result_conflict import (
    AlgorithmResultCompareRequest,
    AlgorithmResultCompareResponse,
    AlgorithmResultConflictTrace,
)
from app.services import (
    algorithm_joint_explanation_service,
    algorithm_result_conflict_service,
    algorithm_result_ingestion_service,
    auth_context_service,
    authorization_service,
)

router = APIRouter(prefix="/algorithm-results")


@router.post("/ingest-summary", response_model=AlgorithmResultIngestionResponse)
def ingest_algorithm_result_summary(
    payload: AlgorithmResultSummaryIn,
    _: None = Depends(authorization_service.require_algorithm_service_credential),
) -> AlgorithmResultIngestionResponse:
    return algorithm_result_ingestion_service.register_result_from_internal_service(payload)


@router.post("/compare", response_model=AlgorithmResultCompareResponse)
def compare_algorithm_results(
    payload: AlgorithmResultCompareRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmResultCompareResponse:
    return algorithm_joint_explanation_service.explain_registered_results(
        payload,
        current_user=current_user,
    )


@router.get("/conflict-traces/{trace_id}", response_model=AlgorithmResultConflictTrace)
def get_algorithm_result_conflict_trace(
    trace_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmResultConflictTrace:
    return algorithm_result_conflict_service.get_conflict_trace(
        trace_id,
        current_user=current_user,
    )
