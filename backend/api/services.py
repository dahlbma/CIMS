from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.inventory import BottleMoveResult, move_bottle
from backend.chemistry.render import render_structure_svg
from backend.models import (
    Bottle,
    BottleEvent,
    Compound,
    CompoundStructure,
    Department,
    ImportBatch,
    ImportStagingRow,
    InventoryRegistration,
    Location,
    LocationType,
    SubLocation,
    SubLocationLocationType,
    Supplier,
    User,
)

from .schemas import (
    BottleEventRead,
    BottleMoveResponse,
    BottleRead,
    CompoundRead,
    DataQualityAliasRead,
    DataQualityRead,
    DataQualitySummaryRead,
    DepartmentRead,
    BottleFilterOptionsRead,
    LocationRead,
    LocationTypeRead,
    SupplierRead,
    SubLocationRead,
    UserRead,
)


class ResourceNotFoundError(RuntimeError):
    pass


def list_compounds(
    session: Session,
    *,
    search: str | None,
    limit: int,
    offset: int,
) -> tuple[list[CompoundRead], int]:
    query = select(Compound).where(Compound.is_active.is_(True))
    if search:
        pattern = f"%{search.strip()}%"
        query = query.where(
            or_(
                Compound.name.ilike(pattern),
                Compound.cas_number.ilike(pattern),
                Compound.cims_id == (
                    int(search) if search.strip().isdigit() else -1
                ),
            )
        )
    total = _count(session, query)
    bottle_counts = (
        select(
            Bottle.cims_id.label("cims_id"),
            func.count().label("bottle_count"),
        )
        .group_by(Bottle.cims_id)
        .subquery()
    )
    records = session.execute(
        query.add_columns(
            func.coalesce(bottle_counts.c.bottle_count, 0).label(
                "bottle_count"
            ),
            CompoundStructure.parse_status,
            CompoundStructure.source_smiles,
            CompoundStructure.canonical_smiles,
            CompoundStructure.inchikey,
            CompoundStructure.parse_error,
        )
        .outerjoin(
            bottle_counts,
            bottle_counts.c.cims_id == Compound.cims_id,
        )
        .outerjoin(
            CompoundStructure,
            CompoundStructure.cims_id == Compound.cims_id,
        )
        .order_by(Compound.name, Compound.cims_id)
        .limit(limit)
        .offset(offset)
    ).all()
    return [
        CompoundRead.model_validate(
            {
                **_orm_values(row[0]),
                "bottle_count": int(row[1]),
                "structure_status": row[2] or "MISSING",
                "source_smiles": row[3],
                "canonical_smiles": row[4],
                "inchikey": row[5],
                "structure_parse_error": row[6],
                "structure_image_url": (
                    f"/api/compounds/{row[0].cims_id}/structure.svg"
                    if row[2] == "VALID"
                    else None
                ),
            }
        )
        for row in records
    ], total


def get_compound(session: Session, cims_id: int) -> CompoundRead:
    record = session.execute(
        select(Compound, CompoundStructure)
        .outerjoin(
            CompoundStructure,
            CompoundStructure.cims_id == Compound.cims_id,
        )
        .where(Compound.cims_id == cims_id)
    ).one_or_none()
    if record is None:
        raise ResourceNotFoundError(f"Compound {cims_id} was not found.")
    structure = record[1]
    bottle_count = session.scalar(
        select(func.count())
        .select_from(Bottle)
        .where(Bottle.cims_id == cims_id)
    )
    return CompoundRead.model_validate(
        {
            **_orm_values(record[0]),
            "bottle_count": int(bottle_count or 0),
            "structure_status": (
                structure.parse_status if structure is not None else "MISSING"
            ),
            "source_smiles": (
                structure.source_smiles if structure is not None else None
            ),
            "canonical_smiles": (
                structure.canonical_smiles
                if structure is not None
                else None
            ),
            "inchikey": (
                structure.inchikey if structure is not None else None
            ),
            "structure_parse_error": (
                structure.parse_error if structure is not None else None
            ),
            "structure_image_url": (
                f"/api/compounds/{cims_id}/structure.svg"
                if structure is not None
                and structure.parse_status == "VALID"
                else None
            ),
        }
    )


def get_compound_structure_svg(
    session: Session,
    *,
    cims_id: int,
    width: int,
    height: int,
) -> str:
    structure = session.get(CompoundStructure, cims_id)
    if (
        structure is None
        or structure.parse_status != "VALID"
        or not structure.canonical_smiles
    ):
        raise ResourceNotFoundError(
            f"Compound {cims_id} has no renderable structure."
        )
    return render_structure_svg(
        structure.canonical_smiles,
        width=width,
        height=height,
    )


def list_bottles(
    session: Session,
    *,
    cims_id: int | None,
    sub_location_id: int | None,
    location_id: int | None,
    user_code: str | None,
    department_id: int | None,
    supplier_id: int | None,
    unit: str | None,
    expiry_from: date | None,
    expiry_to: date | None,
    unclassified: bool | None,
    location_type: str | None,
    status_filter: str | None,
    limit: int,
    offset: int,
) -> tuple[list[BottleRead], int]:
    query = (
        select(Bottle)
        .options(
            joinedload(Bottle.compound),
            joinedload(Bottle.sub_location).joinedload(SubLocation.location),
            joinedload(Bottle.inventory_registration).joinedload(
                InventoryRegistration.department
            ),
            joinedload(Bottle.supplier),
        )
    )
    if cims_id is not None:
        query = query.where(Bottle.cims_id == cims_id)
    if sub_location_id is not None:
        query = query.where(Bottle.sub_location_id == sub_location_id)
    if any(
        value is not None
        for value in (
            location_id,
            user_code,
        )
    ):
        query = query.join(
            SubLocation,
            SubLocation.id == Bottle.sub_location_id,
        )
        if location_id is not None:
            query = query.where(SubLocation.location_id == location_id)
        if user_code is not None:
            query = query.where(SubLocation.user_code == user_code)
    if department_id is not None:
        query = query.join(
            InventoryRegistration,
            InventoryRegistration.id
            == Bottle.inventory_registration_id,
        ).where(
            InventoryRegistration.department_id == department_id
        )
    if location_type is not None:
        query = query.where(Bottle.location_type == location_type)
    if unclassified is True:
        query = query.where(Bottle.location_type.is_(None))
    elif unclassified is False:
        query = query.where(Bottle.location_type.is_not(None))
    if status_filter is not None:
        query = query.where(Bottle.status == status_filter)
    if supplier_id is not None:
        query = query.where(Bottle.supplier_id == supplier_id)
    if unit is not None:
        query = query.where(Bottle.quantity_unit == unit)
    if expiry_from is not None:
        query = query.where(Bottle.expiry_date >= expiry_from)
    if expiry_to is not None:
        query = query.where(Bottle.expiry_date <= expiry_to)
    total = _count(session, query)
    rows = session.scalars(
        query.order_by(Bottle.bottle_id).limit(limit).offset(offset)
    ).unique().all()
    return [BottleRead.model_validate(row) for row in rows], total


def get_bottle(session: Session, bottle_id: str) -> BottleRead:
    row = session.scalars(
        select(Bottle)
        .where(Bottle.bottle_id == bottle_id)
        .options(
            joinedload(Bottle.compound),
            joinedload(Bottle.sub_location).joinedload(SubLocation.location),
            joinedload(Bottle.inventory_registration).joinedload(
                InventoryRegistration.department
            ),
            joinedload(Bottle.supplier),
        )
    ).unique().first()
    if row is None:
        raise ResourceNotFoundError(f"Bottle {bottle_id!r} was not found.")
    return BottleRead.model_validate(row)


def list_bottle_events(
    session: Session,
    *,
    bottle_id: str,
    limit: int,
    offset: int,
) -> tuple[list[BottleEventRead], int]:
    if session.get(Bottle, bottle_id) is None:
        raise ResourceNotFoundError(f"Bottle {bottle_id!r} was not found.")
    query = select(BottleEvent).where(BottleEvent.bottle_id == bottle_id)
    total = _count(session, query)
    rows = session.scalars(
        query.order_by(BottleEvent.occurred_at.desc(), BottleEvent.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [BottleEventRead.model_validate(row) for row in rows], total


def list_locations(
    session: Session,
    *,
    limit: int,
    offset: int,
) -> tuple[list[LocationRead], int]:
    query = select(Location).where(Location.is_active.is_(True))
    total = _count(session, query)
    rows = session.scalars(
        query.order_by(Location.name, Location.id).limit(limit).offset(offset)
    ).all()
    return [LocationRead.model_validate(row) for row in rows], total


def list_sub_locations(
    session: Session,
    *,
    location_id: int | None,
    user_code: str | None,
    kind: str | None,
    bottle_id: str | None,
    limit: int,
    offset: int,
) -> tuple[list[SubLocationRead], int]:
    query = (
        select(SubLocation)
        .where(SubLocation.is_active.is_(True))
        .options(selectinload(SubLocation.accepted_types))
    )
    if location_id is not None:
        query = query.where(SubLocation.location_id == location_id)
    if user_code is not None:
        query = query.where(SubLocation.user_code == user_code)
    if kind is not None:
        query = query.where(SubLocation.kind == kind)
    if bottle_id is not None:
        bottle = session.get(Bottle, bottle_id)
        if bottle is None:
            raise ResourceNotFoundError(
                f"Bottle {bottle_id!r} was not found."
            )
        if bottle.location_type is not None:
            compatible = select(
                SubLocationLocationType.sub_location_id
            ).where(
                SubLocationLocationType.location_type
                == bottle.location_type
            )
            query = query.where(
                or_(
                    SubLocation.kind == "USER",
                    SubLocation.id.in_(compatible),
                )
            )
    total = _count(session, query)
    rows = session.scalars(
        query.order_by(SubLocation.kind, SubLocation.name, SubLocation.id)
        .limit(limit)
        .offset(offset)
    ).unique().all()
    return [SubLocationRead.model_validate(row) for row in rows], total


def list_location_types(session: Session) -> list[LocationTypeRead]:
    rows = session.scalars(
        select(LocationType)
        .where(LocationType.is_active.is_(True))
        .order_by(LocationType.display_name, LocationType.code)
    ).all()
    return [LocationTypeRead.model_validate(row) for row in rows]


def list_users(
    session: Session,
    *,
    limit: int,
    offset: int,
) -> tuple[list[UserRead], int]:
    query = select(User).where(User.is_active.is_(True))
    total = _count(session, query)
    rows = session.scalars(
        query.order_by(User.display_name, User.user_code)
        .limit(limit)
        .offset(offset)
    ).all()
    return [UserRead.model_validate(row) for row in rows], total


def get_bottle_filter_options(
    session: Session,
) -> BottleFilterOptionsRead:
    departments = session.scalars(
        select(Department)
        .where(Department.is_active.is_(True))
        .order_by(Department.name, Department.id)
    ).all()
    suppliers = session.scalars(
        select(Supplier)
        .where(Supplier.is_active.is_(True))
        .order_by(Supplier.name, Supplier.id)
    ).all()
    units = [
        str(value)
        for value in session.scalars(
            select(Bottle.quantity_unit)
            .where(Bottle.quantity_unit.is_not(None))
            .group_by(Bottle.quantity_unit)
            .order_by(Bottle.quantity_unit)
        ).all()
    ]
    return BottleFilterOptionsRead(
        departments=[
            DepartmentRead.model_validate(row) for row in departments
        ],
        suppliers=[
            SupplierRead.model_validate(row) for row in suppliers
        ],
        units=units,
    )


def get_data_quality(session: Session) -> DataQualityRead:
    missing_barcode = session.scalar(
        select(func.count())
        .select_from(ImportStagingRow)
        .where(
            ImportStagingRow.record_kind == "BOTTLE",
            ImportStagingRow.source_barcode.is_(None),
            ImportStagingRow.bottle_id.is_(None),
        )
    )
    missing_structure = session.scalar(
        select(func.count())
        .select_from(Compound)
        .outerjoin(
            CompoundStructure,
            CompoundStructure.cims_id == Compound.cims_id,
        )
        .where(
            or_(
                CompoundStructure.cims_id.is_(None),
                CompoundStructure.parse_status != "VALID",
            )
        )
    )
    no_storage_barcode = session.scalar(
        select(func.count())
        .select_from(SubLocation)
        .where(
            SubLocation.kind == "STORAGE",
            SubLocation.barcode.is_(None),
        )
    )
    unclassified_location_type = session.scalar(
        select(func.count())
        .select_from(Bottle)
        .where(Bottle.location_type.is_(None))
    )
    staged_bottles = session.scalar(
        select(func.count())
        .select_from(ImportStagingRow)
        .where(
            ImportStagingRow.record_kind == "BOTTLE",
            ImportStagingRow.bottle_id.is_(None),
        )
    )
    latest_batch = session.scalars(
        select(ImportBatch)
        .where(ImportBatch.source_file_type == "CSV")
        .order_by(ImportBatch.id.desc())
        .limit(1)
    ).first()
    aliases = (
        (latest_batch.summary or {}).get("user_aliases", [])
        if latest_batch is not None
        else []
    )
    alias_models = [
        DataQualityAliasRead.model_validate(alias) for alias in aliases
    ]
    return DataQualityRead(
        summary=DataQualitySummaryRead(
            missing_barcode=int(missing_barcode or 0),
            missing_structure=int(missing_structure or 0),
            no_storage_barcode=int(no_storage_barcode or 0),
            unclassified_location_type=int(
                unclassified_location_type or 0
            ),
            unresolved_user_aliases=len(alias_models),
            staged_bottles=int(staged_bottles or 0),
        ),
        aliases=alias_models,
    )


def move_inventory_bottle(
    session: Session,
    *,
    bottle_id: str,
    destination_id: int,
    requested_location_type: str | None,
    actor_user_code: str,
) -> BottleMoveResponse:
    result = _move_with_connection(
        session,
        bottle_id=bottle_id,
        destination_id=destination_id,
        requested_location_type=requested_location_type,
        actor_user_code=actor_user_code,
    )
    session.commit()
    return BottleMoveResponse.model_validate(result)


def _move_with_connection(
    session: Session,
    **kwargs,
) -> BottleMoveResult:
    return move_bottle(session.connection(), **kwargs)


def _count(session: Session, query: Select) -> int:
    count_query = select(func.count()).select_from(query.order_by(None).subquery())
    return int(session.scalar(count_query) or 0)


def _orm_values(model: Any) -> dict[str, Any]:
    return {
        column.name: getattr(model, column.name)
        for column in model.__table__.columns
    }
