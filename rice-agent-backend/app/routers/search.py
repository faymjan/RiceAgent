import uuid

from fastapi import APIRouter, Depends

from app.schemas.search import SearchRequest, SearchResponse
from app.services import search_service
from app.services.auth_context_service import CurrentUserContext, get_current_user_context

router = APIRouter()


@router.post("/search", response_model=SearchResponse)
def search(
    req: SearchRequest,
    _current_user: CurrentUserContext = Depends(get_current_user_context),
) -> SearchResponse:
    return search_service.search(
        request_id=str(uuid.uuid4()),
        query=req.query,
        top_k=req.top_k,
        topic_no=req.topic_no,
        risk_control=req.risk_control,
    )
