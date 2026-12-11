from __future__ import annotations

from app.schemas.algorithm_result_conflict import (
    AlgorithmResultCompareRequest,
    AlgorithmResultCompareResponse,
)
from app.services import algorithm_result_conflict_service
from app.services.auth_context_service import CurrentUserContext


LIVE_LLM_JOINT_EXPLANATION_STATUS = "BLOCKED_BY_DATA_POLICY"


def explain_registered_results(
    payload: AlgorithmResultCompareRequest,
    *,
    current_user: CurrentUserContext,
) -> AlgorithmResultCompareResponse:
    """Render only the deterministic, authorized conflict payload.

    External LLM transfer is intentionally disabled for this stage.  A future
    language layer may receive the already-authorized structured summary, but
    it must not add/remove findings, change severity/actions or alter numbers.
    """

    response = algorithm_result_conflict_service.compare_registered_results(
        payload,
        current_user=current_user,
    )
    response.live_llm_joint_explanation = LIVE_LLM_JOINT_EXPLANATION_STATUS
    return response
