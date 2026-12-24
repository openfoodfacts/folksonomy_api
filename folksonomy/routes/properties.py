"""Public read-only property documentation routes."""

import logging
from collections.abc import Mapping

from fastapi import APIRouter, Depends, HTTPException, Request, status

from ..models import PropertyDocumentation, PropertySummary
from ..utils.properties import (
    PropertyLoaderError,
    to_property_summary,
    validate_property_key,
)

logger = logging.getLogger(__name__)

router = APIRouter()

_UNAVAILABLE_DETAIL = "Property documentation is currently unavailable"


def get_property_registry(request: Request) -> Mapping[str, PropertyDocumentation]:
    """Return the startup-loaded property documentation registry from app state."""
    registry = getattr(request.app.state, "properties", None)
    if registry is None:
        logger.error("Property documentation registry is not initialized on app.state")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_UNAVAILABLE_DETAIL,
        )
    return registry


@router.get(
    "/properties",
    response_model=list[PropertySummary],
    tags=["Property Documentation"],
)
async def list_properties(
    registry: Mapping[str, PropertyDocumentation] = Depends(get_property_registry),
) -> list[PropertySummary]:
    """Return summaries for all documented folksonomy properties in sorted key order."""
    return [to_property_summary(registry[key]) for key in sorted(registry)]


@router.get(
    "/properties/{property_key}",
    response_model=PropertyDocumentation,
    tags=["Property Documentation"],
)
async def get_property_documentation(
    property_key: str,
    registry: Mapping[str, PropertyDocumentation] = Depends(get_property_registry),
) -> PropertyDocumentation:
    """Return full YAML documentation for a single folksonomy property key."""
    try:
        validated_key = validate_property_key(property_key)
    except PropertyLoaderError as exc:
        logger.debug("Rejected invalid property key %r: %s", property_key, exc)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid property key",
        ) from exc

    doc = registry.get(validated_key)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property documentation not found",
        )
    return doc
