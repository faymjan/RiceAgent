from __future__ import annotations

from fastapi import APIRouter, Depends

from app.schemas.algorithm_metadata_registry import (
    AlgorithmMetadata,
    AlgorithmMetadataListResponse,
    FertilizerPrescriptionRecommendationResponse,
    ProductCapabilityListResponse,
)
from app.services import algorithm_metadata_registry_service, auth_context_service

router = APIRouter(prefix="/algorithm-registry")


@router.get("", response_model=AlgorithmMetadataListResponse)
def list_algorithm_registry(
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmMetadataListResponse:
    return algorithm_metadata_registry_service.list_algorithms(current_user=current_user)


@router.get("/capabilities", response_model=ProductCapabilityListResponse)
def list_algorithm_capabilities(
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> ProductCapabilityListResponse:
    return algorithm_metadata_registry_service.list_capabilities(current_user=current_user)


@router.get(
    "/recommendations/fertilizer-prescription",
    response_model=FertilizerPrescriptionRecommendationResponse,
)
def recommend_fertilizer_prescription_algorithm(
    has_multispectral_imagery: bool = False,
    has_rgb_imagery: bool = False,
    has_satellite_imagery: bool = False,
    has_aoi: bool = False,
) -> FertilizerPrescriptionRecommendationResponse:
    return algorithm_metadata_registry_service.recommend_fertilizer_prescription_algorithm(
        has_multispectral_imagery=has_multispectral_imagery,
        has_rgb_imagery=has_rgb_imagery,
        has_satellite_imagery=has_satellite_imagery,
        has_aoi=has_aoi,
    )


@router.get("/{algorithm_key}", response_model=AlgorithmMetadata)
def get_algorithm_registry_item(
    algorithm_key: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmMetadata:
    return algorithm_metadata_registry_service.get_algorithm(
        algorithm_key,
        current_user=current_user,
    )

