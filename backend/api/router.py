from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.config import ApiSettings, Role
from backend.inventory import BottleMoveError
from backend.labels import LabelPrintError

from .auth import (
    Principal,
    authenticate_login,
    get_principal,
    require_admin,
    require_reader,
    require_superuser,
)
from .dependencies import get_session
from .schemas import (
    AddBottlesRequest,
    AdjustBottleQuantityRequest,
    BottleEventRead,
    BottleFilterOptionsRead,
    BottleMoveResponse,
    BottleMutationResponse,
    BottleRead,
    ChangeBottleLocationTypeRequest,
    CheckoutBottleRequest,
    CloneBottlePreview,
    CloneBottleRequest,
    CompleteStagedBottleRequest,
    CompoundRead,
    CompoundStructureWrite,
    DataQualityRead,
    DiscardBottleRequest,
    HealthResponse,
    LabelPrintResponse,
    InventoryRegistrationRead,
    LocationRead,
    LocationTypeRead,
    LoginRequest,
    LoginResponse,
    MoveBottleRequest,
    Page,
    PrincipalResponse,
    RegisterCompoundRequest,
    RegisterCompoundStructureRequest,
    RegisterInventoryResponse,
    RestoreBottleRequest,
    StagedBottleRead,
    StructureSearchRequest,
    StructureSearchResponse,
    SubLocationRead,
    UserCreateRequest,
    UserRead,
    UserStatusUpdateRequest,
)
from .services import (
    InventoryOperationError,
    LabelOperationError,
    ResourceNotFoundError,
    StructureAlreadyRegisteredError,
    StructureOperationError,
    UserOperationError,
    add_compound_bottles,
    adjust_inventory_bottle_quantity,
    change_inventory_bottle_location_type,
    complete_staged_bottle,
    create_user,
    clone_inventory_bottle,
    discard_inventory_bottle,
    get_bottle,
    get_compound,
    get_compound_structure_svg,
    get_bottle_filter_options,
    get_data_quality,
    list_bottle_events,
    list_bottles,
    list_compounds,
    list_inventory_registrations,
    list_location_types,
    list_locations,
    list_staged_bottles,
    list_sub_locations,
    list_users,
    move_inventory_bottle,
    print_bottle_label,
    print_sub_location_label,
    preview_bottle_clone,
    register_compound_structure,
    register_compound_inventory,
    restore_inventory_bottle,
    save_compound_structure,
    search_compound_structures,
    set_user_active,
)


router = APIRouter(prefix="/api")
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


@router.post("/login", response_model=LoginResponse)
def login(
    request: LoginRequest,
    app_request: Request,
) -> LoginResponse:
    settings: ApiSettings = app_request.app.state.settings
    if not settings.login_credentials:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Username/password login is not configured.",
        )
    credential = authenticate_login(
        request.username,
        request.password,
        settings.login_credentials,
    )
    if credential is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    return LoginResponse(
        access_token=credential.api_credential.token,
        user_code=credential.api_credential.user_code,
        role=credential.api_credential.role.value,
    )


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
    molecular_weight_order: Literal["asc", "desc"] | None = Query(
        default=None
    ),
    limit: Limit = 50,
    offset: Offset = 0,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> Page[CompoundRead]:
    items, total = list_compounds(
        session,
        search=search,
        molecular_weight_order=molecular_weight_order,
        limit=limit,
        offset=offset,
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/compound-structures",
    response_model=CompoundRead,
    status_code=status.HTTP_201_CREATED,
)
def register_structure(
    request: RegisterCompoundStructureRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> CompoundRead:
    try:
        return register_compound_structure(
            session,
            request=request,
            actor_user_code=principal.user_code,
        )
    except StructureAlreadyRegisteredError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except StructureOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except InventoryOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/compounds",
    response_model=RegisterInventoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_compound(
    request: RegisterCompoundRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> RegisterInventoryResponse:
    try:
        return register_compound_inventory(
            session,
            request=request,
            actor_user_code=principal.user_code,
        )
    except InventoryOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get("/compounds/{cims_id}", response_model=CompoundRead)
def compound(
    cims_id: int,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> CompoundRead:
    return _not_found_to_404(get_compound, session, cims_id)


@router.post(
    "/compounds/{cims_id}/structure",
    response_model=CompoundRead,
)
def save_structure(
    cims_id: int,
    request: CompoundStructureWrite,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> CompoundRead:
    try:
        return save_compound_structure(
            session,
            cims_id=cims_id,
            request=request,
            actor_user_code=principal.user_code,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except StructureOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/compounds/{cims_id}/structure.svg",
    response_class=Response,
    responses={200: {"content": {"image/svg+xml": {}}}},
)
def compound_structure_image(
    cims_id: int,
    width: int = Query(default=320, ge=80, le=1200),
    height: int = Query(default=220, ge=60, le=800),
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> Response:
    try:
        image = get_compound_structure_svg(
            session,
            cims_id=cims_id,
            width=width,
            height=height,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return Response(
        image,
        media_type="image/svg+xml",
        headers={
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/compounds/{cims_id}/registrations",
    response_model=list[InventoryRegistrationRead],
)
def compound_registrations(
    cims_id: int,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> list[InventoryRegistrationRead]:
    try:
        return list_inventory_registrations(session, cims_id=cims_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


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
        bottle_id=None,
        cims_id=cims_id,
        sub_location_id=None,
        location_id=None,
        user_code=None,
        department_id=None,
        supplier_id=None,
        unit=None,
        expiry_from=None,
        expiry_to=None,
        unclassified=None,
        location_type=None,
        status_filter=None,
        limit=limit,
        offset=offset,
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/compounds/{cims_id}/bottles",
    response_model=RegisterInventoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_bottles(
    cims_id: int,
    request: AddBottlesRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> RegisterInventoryResponse:
    try:
        return add_compound_bottles(
            session,
            cims_id=cims_id,
            request=request,
            actor_user_code=principal.user_code,
        )
    except InventoryOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get("/bottles", response_model=Page[BottleRead])
def bottles(
    bottle_id: str | None = Query(default=None, min_length=1, max_length=64),
    cims_id: int | None = None,
    sub_location_id: int | None = None,
    location_id: int | None = None,
    user_code: str | None = Query(default=None, max_length=32),
    department_id: int | None = None,
    supplier_id: int | None = None,
    unit: str | None = Query(default=None, max_length=20),
    expiry_from: date | None = None,
    expiry_to: date | None = None,
    unclassified: bool | None = None,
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
        bottle_id=bottle_id,
        cims_id=cims_id,
        sub_location_id=sub_location_id,
        location_id=location_id,
        user_code=user_code,
        department_id=department_id,
        supplier_id=supplier_id,
        unit=unit,
        expiry_from=expiry_from,
        expiry_to=expiry_to,
        unclassified=unclassified,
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


@router.post(
    "/bottles/{bottle_id}/label",
    response_model=LabelPrintResponse,
)
def print_bottle(
    bottle_id: str,
    request: Request,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> LabelPrintResponse:
    settings: ApiSettings = request.app.state.settings
    try:
        label = print_bottle_label(
            session,
            bottle_id=bottle_id,
            printer=settings.label_printer,
            cups_server=settings.cups_server,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except LabelOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except LabelPrintError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return LabelPrintResponse(
        label_type=label.kind,
        barcode=label.barcode,
        short_text=label.short_text,
        printer=settings.label_printer,
    )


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


@router.post(
    "/bottles/{bottle_id}/checkout",
    response_model=BottleMoveResponse,
)
def checkout(
    bottle_id: str,
    request: CheckoutBottleRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> BottleMoveResponse:
    try:
        return move_inventory_bottle(
            session,
            bottle_id=bottle_id,
            destination_id=request.destination_id,
            requested_location_type=None,
            actor_user_code=principal.user_code,
            required_destination_kind="USER",
        )
    except BottleMoveError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/bottles/{bottle_id}/checkin",
    response_model=BottleMoveResponse,
)
def checkin(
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
            required_destination_kind="PHYSICAL",
        )
    except BottleMoveError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/bottles/{bottle_id}/copy-preview",
    response_model=CloneBottlePreview,
)
def preview_copy_bottle(
    bottle_id: str,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_admin),
) -> CloneBottlePreview:
    try:
        return preview_bottle_clone(session, bottle_id=bottle_id)
    except InventoryOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/bottles/{bottle_id}/copy",
    response_model=BottleMutationResponse,
    status_code=status.HTTP_201_CREATED,
)
def copy_bottle(
    bottle_id: str,
    request: CloneBottleRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> BottleMutationResponse:
    try:
        return clone_inventory_bottle(
            session,
            bottle_id=bottle_id,
            request=request,
            actor_user_code=principal.user_code,
        )
    except InventoryOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/bottles/{bottle_id}/discard",
    response_model=BottleMutationResponse,
)
def discard_bottle(
    bottle_id: str,
    request: DiscardBottleRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> BottleMutationResponse:
    try:
        return discard_inventory_bottle(
            session,
            bottle_id=bottle_id,
            request=request,
            actor_user_code=principal.user_code,
        )
    except InventoryOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/bottles/{bottle_id}/restore",
    response_model=BottleMutationResponse,
)
def restore_bottle(
    bottle_id: str,
    request: RestoreBottleRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> BottleMutationResponse:
    try:
        return restore_inventory_bottle(
            session,
            bottle_id=bottle_id,
            request=request,
            actor_user_code=principal.user_code,
        )
    except InventoryOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/bottles/{bottle_id}/quantity",
    response_model=BottleMutationResponse,
)
def adjust_bottle_quantity(
    bottle_id: str,
    request: AdjustBottleQuantityRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> BottleMutationResponse:
    try:
        return adjust_inventory_bottle_quantity(
            session,
            bottle_id=bottle_id,
            request=request,
            actor_user_code=principal.user_code,
        )
    except InventoryOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/bottles/{bottle_id}/location-type",
    response_model=BottleMutationResponse,
)
def change_bottle_location_type(
    bottle_id: str,
    request: ChangeBottleLocationTypeRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> BottleMutationResponse:
    try:
        return change_inventory_bottle_location_type(
            session,
            bottle_id=bottle_id,
            request=request,
            actor_user_code=principal.user_code,
        )
    except InventoryOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get(
    "/staged-bottles",
    response_model=Page[StagedBottleRead],
)
def staged_bottles(
    limit: Limit = 100,
    offset: Offset = 0,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> Page[StagedBottleRead]:
    items, total = list_staged_bottles(
        session,
        limit=limit,
        offset=offset,
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/staged-bottles/{staging_row_id}/complete",
    response_model=BottleMutationResponse,
)
def complete_staged(
    staging_row_id: int,
    request: CompleteStagedBottleRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> BottleMutationResponse:
    try:
        return complete_staged_bottle(
            session,
            staging_row_id=staging_row_id,
            request=request,
            actor_user_code=principal.user_code,
        )
    except InventoryOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/search/structure",
    response_model=StructureSearchResponse,
)
def structure_search(
    request: StructureSearchRequest,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> StructureSearchResponse:
    try:
        return search_compound_structures(session, request=request)
    except StructureOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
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
    kind: Literal["ROOM", "STORAGE", "USER"] | None = None,
    scanner_label: str | None = Query(
        default=None, min_length=1, max_length=64
    ),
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
            kind=kind,
            scanner_label=scanner_label,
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
    "/sub-locations/{sub_location_id}/label",
    response_model=LabelPrintResponse,
)
def print_sub_location(
    sub_location_id: int,
    request: Request,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> LabelPrintResponse:
    settings: ApiSettings = request.app.state.settings
    try:
        label = print_sub_location_label(
            session,
            sub_location_id=sub_location_id,
            printer=settings.label_printer,
            cups_server=settings.cups_server,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except LabelOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except LabelPrintError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return LabelPrintResponse(
        label_type=label.kind,
        barcode=label.barcode,
        short_text=label.short_text,
        printer=settings.label_printer,
    )


@router.get("/location-types", response_model=list[LocationTypeRead])
def location_types(
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> list[LocationTypeRead]:
    return list_location_types(session)


@router.get(
    "/bottle-filter-options",
    response_model=BottleFilterOptionsRead,
)
def bottle_filter_options(
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> BottleFilterOptionsRead:
    return get_bottle_filter_options(session)


@router.get("/data-quality", response_model=DataQualityRead)
def data_quality(
    session: Session = Depends(get_session),
    _: Principal = Depends(require_reader),
) -> DataQualityRead:
    return get_data_quality(session)


@router.get("/users", response_model=Page[UserRead])
def users(
    include_inactive: bool = False,
    limit: Limit = 100,
    offset: Offset = 0,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_admin),
) -> Page[UserRead]:
    if include_inactive and principal.role != Role.SUPERUSER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Superuser role required.",
        )
    items, total = list_users(
        session,
        include_inactive=include_inactive,
        limit=limit,
        offset=offset,
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/users",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def add_user(
    request: UserCreateRequest,
    session: Session = Depends(get_session),
    _: Principal = Depends(require_superuser),
) -> UserRead:
    try:
        return create_user(session, request=request)
    except UserOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.patch("/users/{user_code}", response_model=UserRead)
def update_user_status(
    user_code: str,
    request: UserStatusUpdateRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(require_superuser),
) -> UserRead:
    try:
        return set_user_active(
            session,
            user_code=user_code,
            is_active=request.is_active,
            actor_user_code=principal.user_code,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except UserOperationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


def _not_found_to_404(function, session: Session, *args):
    try:
        return function(session, *args)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
