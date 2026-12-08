from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.config import ApiSettings
from backend.inventory import BottleMoveError

from .auth import Principal, get_principal, require_admin, require_reader
from .dependencies import get_session
from .schemas import (
    BottleEventRead,
    BottleMoveResponse,
    BottleRead,
    CompoundRead,
    HealthResponse,
    LocationRead,
    LocationTypeRead,
    MoveBottleRequest,
    Page,
    PrincipalResponse,
    SubLocationRead,
    UserRead,
)
from .services import (
    ResourceNotFoundError,
    get_bottle,
    get_compound,
    list_bottle_events,
    list_bottles,
    list_compounds,
    list_location_types,
    list_locations,
    list_sub_locations,
    list_users,
    move_inventory_bottle,
)


router = APIRouter(prefix="/api")
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/health", response_model=HealthResponse)
def authenticated_health(
    request: Request,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> HealthResponse:
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database health check failed.",
        ) from exc
    settings: ApiSettings = request.app.state.settings
    return HealthResponse(
        status="ok",
        database="ok",
        environment=settings.environment,
    )


@router.get("/me", response_model=PrincipalResponse)
def me(
    principal: Principal = Depends(get_principal),
) -> PrincipalResponse:
    return PrincipalResponse(
        user_code=principal.user_code,
        role=principal.role.value,
    )


@router.get("/compounds", response_model=Page[CompoundRead])
def compounds(
    search: str | None = Query(default=None, min_length=1, max_length=255),
    limit: Limit = 50,
    offset: Offset = 0,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> Page[CompoundRead]:
    items, total = list_compounds(
        session,
        search=search,
        limit=limit,
        offset=offset,
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/compounds/{cims_id}", response_model=CompoundRead)
def compound(
    cims_id: int,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> CompoundRead:
    return _not_found_to_404(get_compound, session, cims_id)


@router.get(
    "/compounds/{cims_id}/bottles",
    response_model=Page[BottleRead],
)
def compound_bottles(
    cims_id: int,
    limit: Limit = 100,
    offset: Offset = 0,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> Page[BottleRead]:
    _not_found_to_404(get_compound, session, cims_id)
    items, total = list_bottles(
        session,
        cims_id=cims_id,
        sub_location_id=None,
        location_type=None,
        status_filter=None,
        limit=limit,
        offset=offset,
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/bottles", response_model=Page[BottleRead])
def bottles(
    cims_id: int | None = None,
    sub_location_id: int | None = None,
    location_type: str | None = Query(default=None, max_length=48),
    status_filter: Literal[
        "AVAILABLE", "CHECKED_OUT", "DISCARDED", "MISSING"
    ] | None = Query(default=None, alias="status"),
    limit: Limit = 100,
    offset: Offset = 0,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> Page[BottleRead]:
    items, total = list_bottles(
        session,
        cims_id=cims_id,
        sub_location_id=sub_location_id,
        location_type=location_type,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/bottles/{bottle_id}", response_model=BottleRead)
def bottle(
    bottle_id: str,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> BottleRead:
    return _not_found_to_404(get_bottle, session, bottle_id)


@router.get(
    "/bottles/{bottle_id}/events",
    response_model=Page[BottleEventRead],
)
def bottle_events(
    bottle_id: str,
    limit: Limit = 100,
    offset: Offset = 0,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> Page[BottleEventRead]:
    try:
        items, total = list_bottle_events(
            session,
            bottle_id=bottle_id,
            limit=limit,
            offset=offset,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/bottles/{bottle_id}/move",
    response_model=BottleMoveResponse,
)
def move(
    bottle_id: str,
    request: MoveBottleRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> BottleMoveResponse:
    try:
        return move_inventory_bottle(
            session,
            bottle_id=bottle_id,
            destination_id=request.destination_id,
            requested_location_type=request.requested_location_type,
            actor_user_code=principal.user_code,
        )
    except BottleMoveError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get("/locations", response_model=Page[LocationRead])
def locations(
    limit: Limit = 100,
    offset: Offset = 0,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> Page[LocationRead]:
    items, total = list_locations(
        session,
        limit=limit,
        offset=offset,
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/sub-locations", response_model=Page[SubLocationRead])
def sub_locations(
    location_id: int | None = None,
    user_code: str | None = None,
    bottle_id: str | None = None,
    limit: Limit = 100,
    offset: Offset = 0,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> Page[SubLocationRead]:
    try:
        items, total = list_sub_locations(
            session,
            location_id=location_id,
            user_code=user_code,
            bottle_id=bottle_id,
            limit=limit,
            offset=offset,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/location-types", response_model=list[LocationTypeRead])
def location_types(
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> list[LocationTypeRead]:
    return list_location_types(session)


@router.get("/users", response_model=Page[UserRead])
def users(
    limit: Limit = 100,
    offset: Offset = 0,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_admin),
) -> Page[UserRead]:
    items, total = list_users(
        session,
        limit=limit,
        offset=offset,
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


def _not_found_to_404(function, session: Session, *args):
    try:
        return function(session, *args)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
