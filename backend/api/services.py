from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from itertools import chain
from typing import Any, Literal

from sqlalchemy import Select, String, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.chemistry.render import render_structure_svg
from backend.chemistry.search import (
    StructureSearchCandidate,
    StructureSearchError,
    canonicalize_substructure_query,
    molfile_to_substructure_query,
    search_structures,
)
from backend.chemistry.source import (
    FINGERPRINT_ALGORITHM,
    FINGERPRINT_BITS,
    ParsedSmiles,
    parse_structure_smiles,
)
from backend.importer.contracts import LOCATION_TYPE_VALUES
from backend.importer.source import user_code_for_row
from backend.inventory import BottleMoveResult, move_bottle
from backend.labels import (
    Label,
    normalize_barcode,
    normalize_scanned_barcode,
    print_labels,
)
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
    AddBottlesRequest,
    AdjustBottleQuantityRequest,
    BottleCreate,
    BottleEventRead,
    BottleMoveResponse,
    BottleMutationResponse,
    BottleRead,
    ChangeBottleLocationTypeRequest,
    CloneBottlePreview,
    CloneBottleRequest,
    CompleteStagedBottleRequest,
    CompoundBottleRead,
    CompoundRead,
    DataQualityAliasRead,
    DataQualityRead,
    DataQualitySummaryRead,
    DepartmentRead,
    BottleFilterOptionsRead,
    CompoundStructureWrite,
    DiscardBottleRequest,
    InventoryRegistrationCreate,
    InventoryRegistrationRead,
    LocationRead,
    LocationTypeRead,
    RegisterCompoundRequest,
    RegisterCompoundStructureRequest,
    RegisterInventoryResponse,
    RestoreBottleRequest,
    StagedBottleRead,
    StructureSearchRequest,
    StructureSearchResponse,
    StructureSearchResultRead,
    SupplierRead,
    SubLocationRead,
    UserCreateRequest,
    UserRead,
)


class ResourceNotFoundError(RuntimeError):
    pass


class InventoryOperationError(RuntimeError):
    pass


class StructureOperationError(RuntimeError):
    pass


class LabelOperationError(RuntimeError):
    pass


class UserOperationError(RuntimeError):
    pass


class StructureAlreadyRegisteredError(RuntimeError):
    def __init__(self, cims_id: int) -> None:
        self.cims_id = cims_id
        super().__init__(
            f"This structure is already registered as CIMS {cims_id}."
        )


def list_compounds(
    session: Session,
    *,
    search: str | None,
    molecular_weight_order: Literal["asc", "desc"] | None,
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
    compound_records_query = (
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
    )
    if molecular_weight_order is None:
        compound_records_query = compound_records_query.order_by(
            Compound.name, Compound.cims_id
        )
    else:
        weight_order = (
            Compound.molecular_weight.desc()
            if molecular_weight_order == "desc"
            else Compound.molecular_weight.asc()
        )
        compound_records_query = compound_records_query.order_by(
            Compound.molecular_weight.is_(None),
            weight_order,
            Compound.name,
            Compound.cims_id,
        )
    records = session.execute(
        compound_records_query.limit(limit).offset(offset)
    ).all()
    bottle_locations = _compound_bottle_locations_by_id(
        session,
        [int(row[0].cims_id) for row in records],
    )
    return [
        CompoundRead.model_validate(
            {
                **_orm_values(row[0]),
                "bottle_count": int(row[1]),
                "bottle_locations": bottle_locations.get(
                    row[0].cims_id,
                    [],
                ),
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
    bottle_locations = _compound_bottle_locations_by_id(
        session,
        [cims_id],
    ).get(cims_id, [])
    return CompoundRead.model_validate(
        {
            **_orm_values(record[0]),
            "bottle_count": int(bottle_count or 0),
            "bottle_locations": bottle_locations,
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


def save_compound_structure(
    session: Session,
    *,
    cims_id: int,
    request: CompoundStructureWrite,
    actor_user_code: str,
) -> CompoundRead:
    _require_active_actor(session, actor_user_code)
    compound = session.scalars(
        select(Compound)
        .where(Compound.cims_id == cims_id, Compound.is_active.is_(True))
        .with_for_update()
    ).first()
    if compound is None:
        raise ResourceNotFoundError(f"Compound {cims_id} was not found.")
    parsed = _require_valid_structure(request.source_smiles)
    structure = session.scalars(
        select(CompoundStructure)
        .where(CompoundStructure.cims_id == cims_id)
        .with_for_update()
    ).first()
    if structure is None:
        structure = CompoundStructure(cims_id=cims_id)
        session.add(structure)
    _set_compound_structure(structure, request.source_smiles, parsed)
    compound.molecular_formula = parsed.molecular_formula
    compound.molecular_weight = parsed.molecular_weight
    compound.monoisotopic_mass = parsed.monoisotopic_mass
    _flush_structure_mutation(session)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise StructureOperationError(
            "The structure could not be stored because it conflicts with "
            "an existing database record."
        ) from exc
    return get_compound(session, cims_id)


def register_compound_structure(
    session: Session,
    *,
    request: RegisterCompoundStructureRequest,
    actor_user_code: str,
) -> CompoundRead:
    _require_active_actor(session, actor_user_code)
    name = request.name.strip()
    if not name:
        raise StructureOperationError("Compound name is required.")
    parsed = _require_valid_structure(request.source_smiles)
    existing = _find_existing_structure(
        session,
        canonical_smiles=parsed.canonical_smiles,
    )
    if existing is not None:
        raise StructureAlreadyRegisteredError(existing)
    compound = Compound(
        name=name,
        name_prefix=request.name_prefix,
        cas_number=request.cas_number,
        ec_number=request.ec_number,
        reach_number=request.reach_number,
        index_number=request.index_number,
        internal_references=request.internal_references,
        molecular_formula=parsed.molecular_formula,
        molecular_weight=parsed.molecular_weight,
        monoisotopic_mass=parsed.monoisotopic_mass,
        is_active=True,
    )
    session.add(compound)
    _flush_structure_mutation(session)
    structure = CompoundStructure(cims_id=compound.cims_id)
    _set_compound_structure(
        structure,
        request.source_smiles,
        parsed,
    )
    session.add(structure)
    _flush_structure_mutation(session)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise StructureOperationError(
            "The compound structure could not be registered."
        ) from exc
    return get_compound(session, compound.cims_id)


def search_compound_structures(
    session: Session,
    *,
    request: StructureSearchRequest,
) -> StructureSearchResponse:
    parsed = parse_structure_smiles(request.source_smiles)
    if parsed.parse_status != "VALID" or parsed.canonical_smiles is None:
        raise StructureOperationError(
            parsed.parse_error or "The structure query is invalid."
        )
    records = session.execute(
        select(
            CompoundStructure.cims_id,
            CompoundStructure.canonical_smiles,
            CompoundStructure.fingerprint_blob,
            CompoundStructure.fingerprint_algorithm,
            CompoundStructure.fingerprint_bits,
        )
        .join(Compound, Compound.cims_id == CompoundStructure.cims_id)
        .where(
            Compound.is_active.is_(True),
            CompoundStructure.parse_status == "VALID",
            CompoundStructure.canonical_smiles.is_not(None),
        )
    ).all()
    candidates = [
        StructureSearchCandidate(
            cims_id=int(row.cims_id),
            canonical_smiles=str(row.canonical_smiles),
            fingerprint_blob=row.fingerprint_blob,
            fingerprint_algorithm=row.fingerprint_algorithm,
            fingerprint_bits=(
                int(row.fingerprint_bits)
                if row.fingerprint_bits is not None
                else None
            ),
        )
        for row in records
    ]
    try:
        query_smarts = (
            (
                molfile_to_substructure_query(request.source_molfile)
                if request.source_molfile
                else canonicalize_substructure_query(
                    parsed.canonical_smiles
                )
            )
            if request.mode == "SUBSTRUCTURE"
            else None
        )
        matches, total = search_structures(
            parsed_query=parsed,
            query_smarts=query_smarts,
            mode=request.mode,
            candidates=candidates,
            threshold=request.threshold,
            limit=request.limit,
            offset=request.offset,
        )
    except StructureSearchError as exc:
        raise StructureOperationError(str(exc)) from exc
    compounds = _compound_reads_by_id(
        session,
        [match.cims_id for match in matches],
    )
    items = []
    for match in matches:
        compound = compounds.get(match.cims_id)
        if compound is None:
            raise StructureOperationError(
                f"CIMS {match.cims_id} changed during structure search."
            )
        items.append(
            StructureSearchResultRead.model_validate(
                {
                    **compound.model_dump(),
                    "score": match.score,
                }
            )
        )
    return StructureSearchResponse(
        items=items,
        total=total,
        limit=request.limit,
        offset=request.offset,
        mode=request.mode,
        query_canonical_smiles=parsed.canonical_smiles,
        query_smarts=query_smarts,
        threshold=request.threshold,
    )


def _compound_reads_by_id(
    session: Session,
    cims_ids: list[int],
) -> dict[int, CompoundRead]:
    if not cims_ids:
        return {}
    bottle_counts = (
        select(
            Bottle.cims_id.label("cims_id"),
            func.count().label("bottle_count"),
        )
        .where(Bottle.cims_id.in_(cims_ids))
        .group_by(Bottle.cims_id)
        .subquery()
    )
    records = session.execute(
        select(
            Compound,
            func.coalesce(bottle_counts.c.bottle_count, 0),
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
        .where(Compound.cims_id.in_(cims_ids))
    ).all()
    bottle_locations = _compound_bottle_locations_by_id(session, cims_ids)
    return {
        row[0].cims_id: CompoundRead.model_validate(
            {
                **_orm_values(row[0]),
                "bottle_count": int(row[1]),
                "bottle_locations": bottle_locations.get(
                    row[0].cims_id,
                    [],
                ),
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
    }


def _compound_bottle_locations_by_id(
    session: Session,
    cims_ids: list[int],
) -> dict[int, list[CompoundBottleRead]]:
    if not cims_ids:
        return {}
    rows = session.execute(
        select(
            Bottle.cims_id,
            Bottle.bottle_id,
            func.coalesce(
                User.display_name,
                SubLocation.name,
            ).label("sub_location_name"),
        )
        .join(
            SubLocation,
            SubLocation.id == Bottle.sub_location_id,
        )
        .outerjoin(
            User,
            User.user_code == SubLocation.user_code,
        )
        .where(Bottle.cims_id.in_(cims_ids))
        .order_by(Bottle.cims_id, Bottle.bottle_id)
    ).all()
    locations: dict[int, list[CompoundBottleRead]] = {}
    for row in rows:
        locations.setdefault(int(row.cims_id), []).append(
            CompoundBottleRead(
                bottle_id=row.bottle_id,
                sub_location_name=row.sub_location_name,
            )
        )
    return locations


def list_inventory_registrations(
    session: Session,
    *,
    cims_id: int,
) -> list[InventoryRegistrationRead]:
    compound = session.get(Compound, cims_id)
    if compound is None:
        raise ResourceNotFoundError(f"Compound {cims_id} was not found.")
    counts = dict(
        session.execute(
            select(
                Bottle.inventory_registration_id,
                func.count(Bottle.bottle_id),
            )
            .where(Bottle.cims_id == cims_id)
            .group_by(Bottle.inventory_registration_id)
        ).all()
    )
    rows = session.scalars(
        select(InventoryRegistration)
        .where(InventoryRegistration.cims_id == cims_id)
        .options(
            joinedload(InventoryRegistration.department),
            joinedload(InventoryRegistration.home_sub_location),
        )
        .order_by(
            InventoryRegistration.source_year.desc(),
            InventoryRegistration.id.desc(),
        )
    ).all()
    return [
        InventoryRegistrationRead.model_validate(
            {
                "id": row.id,
                "cims_id": row.cims_id,
                "source_year": row.source_year,
                "source_inventory_id": row.source_inventory_id,
                "department_id": row.department_id,
                "department_name": row.department.name,
                "home_sub_location_id": row.home_sub_location_id,
                "home_sub_location_name": row.home_sub_location.name,
                "local_name": row.local_name,
                "comment_text": row.comment_text,
                "max_stored_quantity_value": (
                    row.max_stored_quantity_value
                ),
                "max_stored_quantity_unit": (
                    row.max_stored_quantity_unit
                ),
                "discarded_at": row.discarded_at,
                "bottle_count": int(counts.get(row.id, 0)),
                "created_at": row.created_at,
                "updated_at": row.updated_at,
            }
        )
        for row in rows
    ]


def list_staged_bottles(
    session: Session,
    *,
    limit: int,
    offset: int,
) -> tuple[list[StagedBottleRead], int]:
    query = (
        select(ImportStagingRow, Compound)
        .outerjoin(Compound, Compound.cims_id == ImportStagingRow.cims_id)
        .where(
            ImportStagingRow.record_kind == "BOTTLE",
            ImportStagingRow.bottle_id.is_(None),
        )
    )
    total = _count(session, query)
    rows = session.execute(
        query.order_by(
            ImportStagingRow.created_at.desc(),
            ImportStagingRow.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    ).all()
    return [
        StagedBottleRead.model_validate(
            {
                "id": row[0].id,
                "import_batch_id": row[0].import_batch_id,
                "source_row_number": row[0].source_row_number,
                "source_year": row[0].source_year,
                "source_inventory_id": row[0].source_inventory_id,
                "source_transaction_id": row[0].source_transaction_id,
                "source_record_type": row[0].source_record_type,
                "candidate_bottle_id": (
                    f"TMP-{row[0].source_transaction_id}"
                    if row[0].source_transaction_id is not None
                    else None
                ),
                "cims_id": row[0].cims_id,
                "compound_name": (
                    row[1].display_name if row[1] is not None else None
                ),
                "inventory_registration_id": (
                    row[0].inventory_registration_id
                ),
                "validation_status": row[0].validation_status,
                "validation_messages": row[0].validation_messages,
                "raw_row": row[0].raw_row,
                "created_at": row[0].created_at,
            }
        )
        for row in rows
    ], total


def list_bottles(
    session: Session,
    *,
    bottle_id: str | None,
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
            joinedload(Bottle.sub_location).options(
                joinedload(SubLocation.location),
                joinedload(SubLocation.user),
            ),
            joinedload(Bottle.inventory_registration).joinedload(
                InventoryRegistration.department
            ),
            joinedload(Bottle.supplier),
        )
    )
    if bottle_id is not None and bottle_id.strip():
        normalized_bottle_id = normalize_scanned_barcode(bottle_id)
        query = query.where(
            Bottle.bottle_id.ilike(f"%{normalized_bottle_id}%")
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
    elif bottle_id is None or not bottle_id.strip():
        query = query.where(Bottle.status != "DISCARDED")
    if supplier_id is not None:
        query = query.where(Bottle.supplier_id == supplier_id)
    if unit is not None:
        query = query.where(Bottle.quantity_unit == unit)
    if expiry_from is not None:
        query = query.where(Bottle.expiry_date >= expiry_from)
    if expiry_to is not None:
        query = query.where(Bottle.expiry_date <= expiry_to)
    query = query.outerjoin(
        CompoundStructure,
        CompoundStructure.cims_id == Bottle.cims_id,
    )
    total = _count(session, query)
    rows = session.execute(
        query.add_columns(
            _created_by_user_code(),
            CompoundStructure.parse_status,
        )
        .order_by(Bottle.bottle_id)
        .limit(limit)
        .offset(offset)
    ).unique().all()
    return [
        BottleRead.model_validate(row[0]).model_copy(
            update={
                "created_by_user_code": row[1],
                "structure_status": row[2] or "MISSING",
            }
        )
        for row in rows
    ], total


def get_bottle(session: Session, bottle_id: str) -> BottleRead:
    bottle_id = normalize_scanned_barcode(bottle_id)
    row = session.execute(
        select(
            Bottle,
            _created_by_user_code(),
            CompoundStructure.parse_status,
        )
        .outerjoin(
            CompoundStructure,
            CompoundStructure.cims_id == Bottle.cims_id,
        )
        .where(Bottle.bottle_id == bottle_id)
        .options(
            joinedload(Bottle.compound),
            joinedload(Bottle.sub_location).options(
                joinedload(SubLocation.location),
                joinedload(SubLocation.user),
            ),
            joinedload(Bottle.inventory_registration).joinedload(
                InventoryRegistration.department
            ),
            joinedload(Bottle.supplier),
        )
    ).unique().first()
    if row is None:
        raise ResourceNotFoundError(f"Bottle {bottle_id!r} was not found.")
    return BottleRead.model_validate(row[0]).model_copy(
        update={
            "created_by_user_code": row[1],
            "structure_status": row[2] or "MISSING",
        }
    )


def print_bottle_label(
    session: Session,
    *,
    bottle_id: str,
    printer: str,
    cups_server: str | None,
) -> Label:
    bottle_id = normalize_scanned_barcode(bottle_id)
    row = session.execute(
        select(Bottle.bottle_id, Compound.molecular_formula)
        .join(Compound, Compound.cims_id == Bottle.cims_id)
        .where(Bottle.bottle_id == bottle_id)
    ).one_or_none()
    if row is None:
        raise ResourceNotFoundError(f"Bottle {bottle_id!r} was not found.")
    formula = str(row.molecular_formula or "").strip()
    if not formula:
        raise LabelOperationError(
            f"Bottle {bottle_id!r} has no molecular formula to print."
        )
    try:
        barcode = normalize_barcode(str(row.bottle_id))
    except ValueError as exc:
        raise LabelOperationError(
            f"Bottle {bottle_id!r} has an invalid barcode."
        ) from exc
    label = Label(
        kind="BOTTLE",
        barcode=barcode,
        short_text=formula,
    )
    print_labels(
        [label],
        printer=printer,
        cups_server=cups_server,
    )
    return label


def print_sub_location_label(
    session: Session,
    *,
    sub_location_id: int,
    printer: str,
    cups_server: str | None,
) -> Label:
    sub_location = session.scalars(
        select(SubLocation).where(
            SubLocation.id == sub_location_id,
            SubLocation.is_active.is_(True),
        ).options(joinedload(SubLocation.user))
    ).first()
    if sub_location is None:
        raise ResourceNotFoundError(
            f"Sub-location {sub_location_id} was not found."
        )
    raw_barcode = str(sub_location.barcode or "").strip()
    if not raw_barcode:
        raise LabelOperationError(
            f"Sub-location {sub_location_id} has no barcode to print."
        )
    try:
        barcode = normalize_barcode(raw_barcode)
    except ValueError as exc:
        raise LabelOperationError(
            f"Sub-location {sub_location_id} has an invalid barcode."
        ) from exc
    name = str(sub_location.display_name).strip()
    if not name:
        raise LabelOperationError(
            f"Sub-location {sub_location_id} has no name to print."
        )
    label = Label(
        kind="SUBLOCATION",
        barcode=barcode,
        short_text=name,
    )
    print_labels(
        [label],
        printer=printer,
        cups_server=cups_server,
    )
    return label


def list_bottle_events(
    session: Session,
    *,
    bottle_id: str,
    limit: int,
    offset: int,
) -> tuple[list[BottleEventRead], int]:
    bottle_id = normalize_scanned_barcode(bottle_id)
    if session.get(Bottle, bottle_id) is None:
        raise ResourceNotFoundError(f"Bottle {bottle_id!r} was not found.")
    query = select(BottleEvent).where(BottleEvent.bottle_id == bottle_id)
    total = _count(session, query)
    rows = session.execute(
        select(BottleEvent, User.display_name)
        .outerjoin(
            User,
            User.user_code == BottleEvent.actor_user_code,
        )
        .where(BottleEvent.bottle_id == bottle_id)
        .order_by(BottleEvent.occurred_at.desc(), BottleEvent.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [
        _bottle_event_read(row[0], row[1])
        for row in rows
    ], total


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
    scanner_label: str | None,
    bottle_id: str | None,
    limit: int,
    offset: int,
) -> tuple[list[SubLocationRead], int]:
    query = (
        select(SubLocation)
        .where(
            SubLocation.is_active.is_(True),
            SubLocation.location_id.in_(
                select(Location.id).where(Location.is_active.is_(True))
            ),
            or_(
                SubLocation.kind != "USER",
                SubLocation.user_code.in_(
                    select(User.user_code).where(
                        User.is_active.is_(True)
                    )
                ),
            ),
        )
        .outerjoin(
            User,
            User.user_code == SubLocation.user_code,
        )
        .options(
            selectinload(SubLocation.accepted_types),
            joinedload(SubLocation.user),
        )
    )
    if location_id is not None:
        query = query.where(SubLocation.location_id == location_id)
    if user_code is not None:
        query = query.where(SubLocation.user_code == user_code)
    if kind is not None:
        query = query.where(SubLocation.kind == kind)
    if scanner_label is not None:
        normalized_scanner_label = normalize_scanned_barcode(scanner_label)
        stored_scanner_label = func.coalesce(
            SubLocation.barcode,
            cast(SubLocation.source_storage_id, String),
        )
        query = query.where(
            func.lower(stored_scanner_label)
            == normalized_scanner_label.lower()
        )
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
        query.order_by(
            SubLocation.kind,
            func.coalesce(User.display_name, SubLocation.name),
            SubLocation.id,
        )
        .limit(limit)
        .offset(offset)
    ).unique().all()
    return [
        SubLocationRead.model_validate(row).model_copy(
            update={"name": row.display_name}
        )
        for row in rows
    ], total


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
    include_inactive: bool = False,
    limit: int,
    offset: int,
) -> tuple[list[UserRead], int]:
    query = select(User)
    if not include_inactive:
        query = query.where(User.is_active.is_(True))
    total = _count(session, query)
    rows = session.scalars(
        query.order_by(User.display_name, User.user_code)
        .limit(limit)
        .offset(offset)
    ).all()
    return [UserRead.model_validate(row) for row in rows], total


def create_user(
    session: Session,
    *,
    request: UserCreateRequest,
) -> UserRead:
    display_name = request.display_name.strip()
    email = request.email.strip() if request.email else None
    if not display_name:
        raise UserOperationError("Display name is required.")
    # Serialize user creation through the hub before allocating the next code.
    user_hubs = session.scalars(
        select(Location.id).where(
            Location.kind == "USER_HUB",
            Location.is_active.is_(True),
        ).with_for_update()
    ).all()
    if len(user_hubs) != 1:
        raise UserOperationError(
            "A single active user hub is required to add a CIMS user."
        )
    user_code = _next_user_code(session)
    user = User(
        user_code=user_code,
        display_name=display_name,
        email=email,
        is_active=True,
    )
    session.add(user)
    session.add(
        SubLocation(
            location_id=int(user_hubs[0]),
            name=display_name,
            kind="USER",
            barcode=user_code,
            user=user,
            user_code=user_code,
            is_active=True,
        )
    )
    try:
        session.flush()
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise UserOperationError(
            f"User {user_code!r} could not be created."
        ) from exc
    return UserRead.model_validate(user)


def _next_user_code(session: Session) -> str:
    user_codes = session.scalars(
        select(User.user_code)
        .where(User.user_code.regexp_match(r"^r[0-9]+$"))
        .with_for_update()
    ).all()
    max_number = max(
        (int(str(code)[1:]) for code in user_codes),
        default=0,
    )
    if max_number >= 9_999:
        raise UserOperationError("No r#### user codes remain.")
    return f"r{max_number + 1:04d}"


def set_user_active(
    session: Session,
    *,
    user_code: str,
    is_active: bool,
    actor_user_code: str,
) -> UserRead:
    user = session.scalars(
        select(User)
        .where(User.user_code == user_code)
        .with_for_update()
    ).first()
    if user is None:
        raise ResourceNotFoundError(f"User {user_code!r} was not found.")
    if user_code == actor_user_code and not is_active:
        raise UserOperationError(
            "The signed-in superuser cannot deactivate their own account."
        )
    user.is_active = is_active
    try:
        session.flush()
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise UserOperationError(
            f"User {user_code!r} could not be updated."
        ) from exc
    return UserRead.model_validate(user)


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


def register_compound_inventory(
    session: Session,
    *,
    request: RegisterCompoundRequest,
    actor_user_code: str,
) -> RegisterInventoryResponse:
    _require_active_actor(session, actor_user_code)
    barcodes = _validate_new_barcodes(
        session,
        [bottle.bottle_id for bottle in request.bottles],
    )
    compound_name = _required_text(request.name, "Compound name")
    department = _require_active_department(
        session,
        request.registration.department_id,
    )
    home_sub_location, _ = _lock_sub_location(
        session,
        request.registration.home_sub_location_id,
    )

    compound = Compound(
        name=compound_name,
        name_prefix=request.name_prefix,
        cas_number=request.cas_number,
        ec_number=request.ec_number,
        reach_number=request.reach_number,
        index_number=request.index_number,
        internal_references=request.internal_references,
        molecular_weight=request.molecular_weight,
        is_active=True,
    )
    session.add(compound)
    _flush_mutation(session)
    registration = InventoryRegistration(
        cims_id=compound.cims_id,
        department_id=department.id,
        home_sub_location_id=home_sub_location.id,
        local_name=request.registration.local_name,
        comment_text=request.registration.comment_text,
        max_stored_quantity_value=(
            request.registration.max_stored_quantity_value
        ),
        max_stored_quantity_unit=(
            request.registration.max_stored_quantity_unit
        ),
    )
    session.add(registration)
    _flush_mutation(session)
    for payload, barcode in zip(request.bottles, barcodes, strict=True):
        _add_manual_bottle(
            session,
            request=payload,
            barcode=barcode,
            cims_id=compound.cims_id,
            registration_id=registration.id,
            actor_user_code=actor_user_code,
        )
    _flush_mutation(session)
    _commit_mutation(session)
    return RegisterInventoryResponse(
        cims_id=compound.cims_id,
        inventory_registration_id=registration.id,
        bottle_ids=barcodes,
    )


def add_compound_bottles(
    session: Session,
    *,
    cims_id: int,
    request: AddBottlesRequest,
    actor_user_code: str,
) -> RegisterInventoryResponse:
    _require_active_actor(session, actor_user_code)
    compound = session.get(Compound, cims_id)
    if compound is None or not compound.is_active:
        raise InventoryOperationError(
            f"Compound {cims_id} does not exist or is inactive."
        )
    registration = session.scalars(
        select(InventoryRegistration)
        .where(
            InventoryRegistration.id
            == request.inventory_registration_id,
            InventoryRegistration.cims_id == cims_id,
        )
        .with_for_update()
    ).first()
    if registration is None:
        raise InventoryOperationError(
            f"Registration {request.inventory_registration_id} does not "
            f"belong to compound {cims_id}."
        )
    if registration.discarded_at is not None:
        raise InventoryOperationError(
            "Cannot add bottles to a discarded inventory registration."
        )
    barcodes = _validate_new_barcodes(
        session,
        [bottle.bottle_id for bottle in request.bottles],
    )
    for payload, barcode in zip(request.bottles, barcodes, strict=True):
        _add_manual_bottle(
            session,
            request=payload,
            barcode=barcode,
            cims_id=cims_id,
            registration_id=registration.id,
            actor_user_code=actor_user_code,
        )
    _flush_mutation(session)
    _commit_mutation(session)
    return RegisterInventoryResponse(
        cims_id=cims_id,
        inventory_registration_id=registration.id,
        bottle_ids=barcodes,
    )


def clone_inventory_bottle(
    session: Session,
    *,
    bottle_id: str,
    request: CloneBottleRequest,
    actor_user_code: str,
) -> BottleMutationResponse:
    _require_active_actor(session, actor_user_code)
    registered_by = _require_active_actor(
        session, request.registered_by_user_code
    )
    source = _lock_bottle(session, bottle_id)
    compound = session.get(Compound, source.cims_id)
    if compound is None or not compound.is_active:
        raise InventoryOperationError(
            f"Compound {source.cims_id} does not exist or is inactive."
        )
    registration = session.scalars(
        select(InventoryRegistration)
        .where(InventoryRegistration.id == source.inventory_registration_id)
        .with_for_update()
    ).one_or_none()
    if registration is None:
        raise InventoryOperationError(
            "The source inventory registration no longer exists."
        )
    if registration.discarded_at is not None:
        raise InventoryOperationError(
            "Cannot create a bottle for a discarded inventory registration."
        )
    supplied_fields = request.model_fields_set
    registrar_location = session.scalars(
        select(SubLocation)
        .where(
            SubLocation.kind == "USER",
            SubLocation.user_code == registered_by.user_code,
            SubLocation.is_active.is_(True),
        )
        .with_for_update()
    ).one_or_none()
    if registrar_location is None:
        raise InventoryOperationError(
            f"User {registered_by.user_code!r} has no active personal "
            "location."
        )
    final_sub_location_id = registrar_location.id
    destination, accepted_types = _lock_sub_location(
        session, final_sub_location_id
    )
    final_location_type = (
        request.location_type
        if "location_type" in supplied_fields
        else source.location_type
    )
    if final_location_type is not None:
        _require_active_location_type(session, final_location_type)
        if (
            destination.kind != "USER"
            and final_location_type not in accepted_types
        ):
            raise InventoryOperationError(
                f"Sub-location {destination.id} no longer accepts "
                f"location_type {final_location_type!r}."
            )
    final_quantity_value = (
        request.quantity_value
        if "quantity_value" in supplied_fields
        else source.quantity_value
    )
    final_quantity_unit = (
        request.quantity_unit
        if "quantity_unit" in supplied_fields
        else source.quantity_unit
    )
    if (final_quantity_value is None) != (final_quantity_unit is None):
        raise InventoryOperationError(
            "Quantity and unit must be supplied together."
        )
    final_supplier_id = (
        request.supplier_id
        if "supplier_id" in supplied_fields
        else source.supplier_id
    )
    if final_supplier_id is not None:
        supplier = session.scalars(
            select(Supplier).where(
                Supplier.id == final_supplier_id,
                Supplier.is_active.is_(True),
            )
        ).first()
        if supplier is None:
            raise InventoryOperationError(
                f"Supplier {final_supplier_id} does not exist or is inactive."
            )
    normalized_quantity_unchanged = (
        final_quantity_value == source.quantity_value
        and final_quantity_unit == source.quantity_unit
    )
    final_expiry_date = (
        request.expiry_date
        if "expiry_date" in supplied_fields
        else source.expiry_date
    )
    if "expiry_raw" in supplied_fields:
        final_expiry_raw = request.expiry_raw
    elif final_expiry_date != source.expiry_date:
        final_expiry_raw = (
            final_expiry_date.isoformat()
            if final_expiry_date is not None
            else None
        )
    else:
        final_expiry_raw = source.expiry_raw

    new_bottle_id = _generate_bottle_id(session)
    _validate_barcode_available(session, new_bottle_id)
    status = (
        "CHECKED_OUT" if destination.kind == "USER" else "AVAILABLE"
    )
    bottle = Bottle(
        bottle_id=new_bottle_id,
        cims_id=source.cims_id,
        inventory_registration_id=source.inventory_registration_id,
        sub_location_id=destination.id,
        location_type=final_location_type,
        quantity_value=final_quantity_value,
        quantity_unit=final_quantity_unit,
        normalized_quantity_value=(
            source.normalized_quantity_value
            if normalized_quantity_unchanged
            else None
        ),
        normalized_quantity_unit=(
            source.normalized_quantity_unit
            if normalized_quantity_unchanged
            else None
        ),
        item_count=(
            request.item_count
            if "item_count" in supplied_fields
            else source.item_count
        ),
        supplier_id=final_supplier_id,
        purchaser_reference=(
            request.purchaser_reference
            if "purchaser_reference" in supplied_fields
            else source.purchaser_reference
        ),
        article_number=(
            request.article_number
            if "article_number" in supplied_fields
            else source.article_number
        ),
        concentration=(
            request.concentration
            if "concentration" in supplied_fields
            else source.concentration
        ),
        package_size=(
            request.package_size
            if "package_size" in supplied_fields
            else source.package_size
        ),
        package_unit=(
            request.package_unit
            if "package_unit" in supplied_fields
            else source.package_unit
        ),
        quality=(
            request.quality
            if "quality" in supplied_fields
            else source.quality
        ),
        batch_number=(
            request.batch_number
            if "batch_number" in supplied_fields
            else source.batch_number
        ),
        expiry_raw=final_expiry_raw,
        expiry_date=final_expiry_date,
        free_text=(
            request.free_text
            if "free_text" in supplied_fields
            else source.free_text
        ),
        import_country=(
            request.import_country
            if "import_country" in supplied_fields
            else source.import_country
        ),
        status=status,
        is_placeholder_id=False,
        source_record_type="MANUAL",
    )
    session.add(bottle)
    _flush_mutation(session)
    event = BottleEvent(
        bottle_id=new_bottle_id,
        event_type="REGISTERED",
        actor_user_code=registered_by.user_code,
        to_sub_location_id=destination.id,
        new_status=status,
        new_location_type=final_location_type,
        note=(
            f"Bottle created from bottle {source.bottle_id} and assigned "
            f"to {registered_by.display_name}."
        ),
    )
    session.add(event)
    _flush_mutation(session)
    event_id = event.id
    _commit_mutation(session)
    return _bottle_mutation_response(session, new_bottle_id, event_id)


def preview_bottle_clone(
    session: Session,
    *,
    bottle_id: str,
) -> CloneBottlePreview:
    bottle_id = normalize_scanned_barcode(bottle_id)
    source = session.get(Bottle, bottle_id)
    if source is None:
        raise InventoryOperationError(f"Bottle {bottle_id!r} was not found.")
    return CloneBottlePreview(new_bottle_id=_generate_bottle_id(session))


def complete_staged_bottle(
    session: Session,
    *,
    staging_row_id: int,
    request: CompleteStagedBottleRequest,
    actor_user_code: str,
) -> BottleMutationResponse:
    _require_active_actor(session, actor_user_code)
    barcode = _validate_new_barcode(request.bottle_id)
    _validate_barcode_available(session, barcode)
    staged = session.scalars(
        select(ImportStagingRow)
        .where(ImportStagingRow.id == staging_row_id)
        .with_for_update()
    ).first()
    if (
        staged is None
        or staged.record_kind != "BOTTLE"
        or staged.bottle_id is not None
    ):
        raise InventoryOperationError(
            "The selected staging row is not an incomplete bottle row."
        )
    if staged.cims_id is None or staged.inventory_registration_id is None:
        raise InventoryOperationError(
            "The staging row is not linked to a compound and registration."
        )
    registration = session.scalars(
        select(InventoryRegistration)
        .where(
            InventoryRegistration.id
            == staged.inventory_registration_id,
            InventoryRegistration.cims_id == staged.cims_id,
        )
        .with_for_update()
    ).first()
    if registration is None:
        raise InventoryOperationError(
            "The staging row registration link is invalid."
        )
    raw = staged.raw_row
    if not isinstance(raw, dict):
        raise InventoryOperationError("The staging row raw data is invalid.")
    destination = _staged_destination(session, raw)
    accepted_types = _lock_accepted_types(session, destination.id)
    location_type = _staged_location_type(
        session,
        raw=raw,
        requested=request.location_type,
        destination=destination,
        accepted_types=accepted_types,
    )
    source_year = _raw_int(raw, "Year")
    source_transaction_id = _raw_int(raw, "transid")
    if source_year is not None and source_transaction_id is not None:
        duplicate_source = session.scalar(
            select(Bottle.bottle_id).where(
                Bottle.source_transaction_year == source_year,
                Bottle.source_transaction_id == source_transaction_id,
            )
        )
        if duplicate_source is not None:
            raise InventoryOperationError(
                f"Source transaction {source_year}/{source_transaction_id} "
                "has already been materialized."
            )

    supplier_id = _staged_supplier_id(session, raw)
    discarded_at = _raw_date(raw, "Discarded") or _raw_date(
        raw, "kasserad"
    )
    expiry_raw = _raw_text(raw, "bastfore")
    status = (
        "DISCARDED"
        if discarded_at is not None
        else (
            "CHECKED_OUT"
            if destination.kind == "USER"
            else "AVAILABLE"
        )
    )
    bottle = Bottle(
        bottle_id=barcode,
        cims_id=staged.cims_id,
        inventory_registration_id=registration.id,
        source_transaction_year=source_year,
        source_transaction_id=source_transaction_id,
        source_record_type=staged.source_record_type,
        sub_location_id=destination.id,
        location_type=location_type,
        quantity_value=_raw_decimal(raw, "amount"),
        quantity_unit=_raw_text(raw, "unit"),
        normalized_quantity_value=_raw_decimal(raw, "normalisedamount"),
        normalized_quantity_unit=_raw_text(raw, "normalicedunit"),
        item_count=_raw_int(raw, "antal"),
        supplier_id=supplier_id,
        purchaser_reference=_raw_text(raw, "Beställare"),
        article_number=_raw_text(raw, "artnr"),
        concentration=_raw_text(raw, "conc"),
        package_size=_raw_text(raw, "pack_size"),
        package_unit=_raw_text(raw, "pack_unit"),
        quality=_raw_text(raw, "quality"),
        batch_number=_raw_text(raw, "batch"),
        expiry_raw=expiry_raw,
        expiry_date=(
            None if not expiry_raw or expiry_raw == "0"
            else _raw_date(raw, "bastfore")
        ),
        free_text=_raw_text(raw, "Fritext"),
        import_country=_raw_text(raw, "Importland"),
        status=status,
        is_placeholder_id=False,
        discarded_at=discarded_at,
        discard_reason=_staged_discard_reason(raw),
        import_batch_id=staged.import_batch_id,
        import_row_number=staged.source_row_number,
    )
    session.add(bottle)
    _flush_mutation(session)
    event = BottleEvent(
        bottle_id=bottle.bottle_id,
        event_type="REGISTERED",
        actor_user_code=actor_user_code,
        to_sub_location_id=destination.id,
        new_status=status,
        new_location_type=location_type,
        note=(
            f"Completed staged import row {staged.source_row_number} "
            f"with barcode {barcode}."
        ),
    )
    session.add(event)
    staged.source_barcode = barcode
    staged.bottle_id = barcode
    staged.validation_status = "IMPORTED"
    _flush_mutation(session)
    event_id = event.id
    _commit_mutation(session)
    return _bottle_mutation_response(session, bottle.bottle_id, event_id)


def discard_inventory_bottle(
    session: Session,
    *,
    bottle_id: str,
    request: DiscardBottleRequest,
    actor_user_code: str,
) -> BottleMutationResponse:
    _require_active_actor(session, actor_user_code)
    discard_actor = _require_active_actor(
        session, request.actor_user_code
    )
    bottle = _lock_bottle(session, bottle_id)
    if bottle.status == "DISCARDED":
        raise InventoryOperationError("The bottle is already discarded.")
    reason = _required_text(request.reason, "Discard reason")
    previous_status = bottle.status
    bottle.status = "DISCARDED"
    bottle.discarded_at = date.today()
    bottle.discard_reason = reason
    event = BottleEvent(
        bottle_id=bottle.bottle_id,
        event_type="DISCARDED",
        actor_user_code=discard_actor.user_code,
        from_sub_location_id=bottle.sub_location_id,
        to_sub_location_id=bottle.sub_location_id,
        previous_status=previous_status,
        new_status="DISCARDED",
        note=reason,
    )
    session.add(event)
    _flush_mutation(session)
    event_id = event.id
    _commit_mutation(session)
    return _bottle_mutation_response(session, bottle_id, event_id)


def restore_inventory_bottle(
    session: Session,
    *,
    bottle_id: str,
    request: RestoreBottleRequest,
    actor_user_code: str,
) -> BottleMutationResponse:
    _require_active_actor(session, actor_user_code)
    bottle = _lock_bottle(session, bottle_id)
    if bottle.status != "DISCARDED":
        raise InventoryOperationError(
            "Only a discarded bottle can be restored."
        )
    destination, _ = _lock_sub_location(
        session,
        bottle.sub_location_id,
    )
    new_status = (
        "CHECKED_OUT" if destination.kind == "USER" else "AVAILABLE"
    )
    reason = _required_text(request.reason, "Restore reason")
    bottle.status = new_status
    bottle.discarded_at = None
    bottle.discard_reason = None
    event = BottleEvent(
        bottle_id=bottle.bottle_id,
        event_type="RESTORED",
        actor_user_code=actor_user_code,
        from_sub_location_id=bottle.sub_location_id,
        to_sub_location_id=bottle.sub_location_id,
        previous_status="DISCARDED",
        new_status=new_status,
        note=reason,
    )
    session.add(event)
    _flush_mutation(session)
    event_id = event.id
    _commit_mutation(session)
    return _bottle_mutation_response(session, bottle_id, event_id)


def adjust_inventory_bottle_quantity(
    session: Session,
    *,
    bottle_id: str,
    request: AdjustBottleQuantityRequest,
    actor_user_code: str,
) -> BottleMutationResponse:
    _require_active_actor(session, actor_user_code)
    bottle = _lock_bottle(session, bottle_id)
    reason = _required_text(request.reason, "Quantity adjustment reason")
    new_unit = request.quantity_unit or bottle.quantity_unit
    if not new_unit:
        raise InventoryOperationError(
            "A quantity unit is required for this adjustment."
        )
    previous_value = bottle.quantity_value
    previous_unit = bottle.quantity_unit
    if (
        previous_value == request.quantity_value
        and previous_unit == new_unit
    ):
        raise InventoryOperationError(
            "The requested quantity is unchanged."
        )
    delta = (
        request.quantity_value - previous_value
        if previous_value is not None and previous_unit == new_unit
        else None
    )
    bottle.quantity_value = request.quantity_value
    bottle.quantity_unit = new_unit
    bottle.normalized_quantity_value = None
    bottle.normalized_quantity_unit = None
    event = BottleEvent(
        bottle_id=bottle.bottle_id,
        event_type="QUANTITY_ADJUSTED",
        actor_user_code=actor_user_code,
        quantity_delta=delta,
        note=(
            f"Quantity changed from "
            f"{previous_value if previous_value is not None else 'unknown'}"
            f" {previous_unit or ''} to {request.quantity_value} {new_unit}. "
            f"{reason}"
        ).replace("  ", " "),
    )
    session.add(event)
    _flush_mutation(session)
    event_id = event.id
    _commit_mutation(session)
    return _bottle_mutation_response(session, bottle_id, event_id)


def change_inventory_bottle_location_type(
    session: Session,
    *,
    bottle_id: str,
    request: ChangeBottleLocationTypeRequest,
    actor_user_code: str,
) -> BottleMutationResponse:
    _require_active_actor(session, actor_user_code)
    bottle = _lock_bottle(session, bottle_id)
    new_location_type = request.location_type.strip()
    _require_active_location_type(session, new_location_type)
    if bottle.location_type == new_location_type:
        raise InventoryOperationError(
            "The requested location_type is unchanged."
        )
    destination, accepted_types = _lock_sub_location(
        session,
        bottle.sub_location_id,
    )
    if (
        destination.kind != "USER"
        and new_location_type not in accepted_types
    ):
        raise InventoryOperationError(
            "The current physical location does not accept the new "
            "location_type."
        )
    previous_location_type = bottle.location_type
    reason = _required_text(request.reason, "Location type change reason")
    bottle.location_type = new_location_type
    event = BottleEvent(
        bottle_id=bottle.bottle_id,
        event_type="LOCATION_TYPE_CHANGED",
        actor_user_code=actor_user_code,
        previous_location_type=previous_location_type,
        new_location_type=new_location_type,
        note=reason,
    )
    session.add(event)
    _flush_mutation(session)
    event_id = event.id
    _commit_mutation(session)
    return _bottle_mutation_response(session, bottle_id, event_id)


def move_inventory_bottle(
    session: Session,
    *,
    bottle_id: str,
    destination_id: int,
    requested_location_type: str | None,
    actor_user_code: str,
    required_destination_kind: str | None = None,
) -> BottleMoveResponse:
    bottle_id = normalize_scanned_barcode(bottle_id)
    result = _move_with_connection(
        session,
        bottle_id=bottle_id,
        destination_id=destination_id,
        requested_location_type=requested_location_type,
        actor_user_code=actor_user_code,
        required_destination_kind=required_destination_kind,
    )
    session.commit()
    return BottleMoveResponse.model_validate(result)


def _add_manual_bottle(
    session: Session,
    *,
    request: BottleCreate,
    barcode: str,
    cims_id: int,
    registration_id: int,
    actor_user_code: str,
) -> Bottle:
    destination, accepted_types = _lock_sub_location(
        session,
        request.sub_location_id,
    )
    _require_active_location_type(session, request.location_type)
    if (
        destination.kind != "USER"
        and request.location_type not in accepted_types
    ):
        raise InventoryOperationError(
            f"Sub-location {destination.id} does not accept "
            f"location_type {request.location_type!r}."
        )
    supplier_id = request.supplier_id
    if supplier_id is not None:
        supplier = session.scalars(
            select(Supplier).where(
                Supplier.id == supplier_id,
                Supplier.is_active.is_(True),
            )
        ).first()
        if supplier is None:
            raise InventoryOperationError(
                f"Supplier {supplier_id} does not exist or is inactive."
            )
    status = (
        "CHECKED_OUT" if destination.kind == "USER" else "AVAILABLE"
    )
    bottle = Bottle(
        bottle_id=barcode,
        cims_id=cims_id,
        inventory_registration_id=registration_id,
        sub_location_id=destination.id,
        location_type=request.location_type,
        quantity_value=request.quantity_value,
        quantity_unit=request.quantity_unit,
        item_count=request.item_count,
        supplier_id=supplier_id,
        purchaser_reference=request.purchaser_reference,
        article_number=request.article_number,
        concentration=request.concentration,
        package_size=request.package_size,
        package_unit=request.package_unit,
        quality=request.quality,
        batch_number=request.batch_number,
        expiry_raw=(
            request.expiry_date.isoformat()
            if request.expiry_date is not None
            else None
        ),
        expiry_date=request.expiry_date,
        free_text=request.free_text,
        import_country=request.import_country,
        status=status,
        is_placeholder_id=False,
        source_record_type="MANUAL",
    )
    session.add(bottle)
    _flush_mutation(session)
    session.add(
        BottleEvent(
            bottle_id=barcode,
            event_type="REGISTERED",
            actor_user_code=actor_user_code,
            to_sub_location_id=destination.id,
            new_status=status,
            new_location_type=request.location_type,
            note="Bottle registered through the CIMS inventory workflow.",
        )
    )
    return bottle


def _require_active_actor(session: Session, user_code: str) -> User:
    actor = session.scalars(
        select(User).where(
            User.user_code == user_code,
            User.is_active.is_(True),
        )
    ).first()
    if actor is None:
        raise InventoryOperationError(
            f"Actor user {user_code!r} does not exist or is inactive."
        )
    return actor


def _require_valid_structure(source_smiles: str) -> ParsedSmiles:
    parsed = parse_structure_smiles(source_smiles)
    if (
        parsed.parse_status != "VALID"
        or parsed.canonical_smiles is None
        or parsed.fingerprint_blob is None
    ):
        raise StructureOperationError(
            parsed.parse_error or "The submitted structure is invalid."
        )
    return parsed


def _set_compound_structure(
    structure: CompoundStructure,
    source_smiles: str,
    parsed: ParsedSmiles,
) -> None:
    structure.source_smiles = source_smiles
    structure.canonical_smiles = parsed.canonical_smiles
    structure.inchi = parsed.inchi
    structure.inchikey = parsed.inchikey
    structure.fingerprint_algorithm = FINGERPRINT_ALGORITHM
    structure.fingerprint_bits = FINGERPRINT_BITS
    structure.fingerprint_blob = parsed.fingerprint_blob
    structure.parse_status = "VALID"
    structure.parse_error = None


def _find_existing_structure(
    session: Session,
    *,
    canonical_smiles: str,
) -> int | None:
    query = (
        select(
            CompoundStructure.cims_id,
            CompoundStructure.canonical_smiles,
        )
        .join(Compound, Compound.cims_id == CompoundStructure.cims_id)
        .where(
            Compound.is_active.is_(True),
            CompoundStructure.parse_status == "VALID",
            CompoundStructure.canonical_smiles == canonical_smiles,
        )
    )
    for cims_id, _ in session.execute(
        query.order_by(CompoundStructure.cims_id)
    ):
        return int(cims_id)
    return None


def _require_active_department(
    session: Session,
    department_id: int,
) -> Department:
    department = session.scalars(
        select(Department).where(
            Department.id == department_id,
            Department.is_active.is_(True),
        )
    ).first()
    if department is None:
        raise InventoryOperationError(
            f"Department {department_id} does not exist or is inactive."
        )
    return department


def _require_active_location_type(
    session: Session,
    location_type: str,
) -> LocationType:
    record = session.get(LocationType, location_type)
    if record is None or not record.is_active:
        raise InventoryOperationError(
            f"Unknown or inactive location_type: {location_type!r}."
        )
    return record


def _lock_sub_location(
    session: Session,
    sub_location_id: int,
) -> tuple[SubLocation, set[str]]:
    sub_location = session.scalars(
        select(SubLocation)
        .where(
            SubLocation.id == sub_location_id,
            SubLocation.is_active.is_(True),
        )
        .with_for_update()
    ).first()
    if sub_location is None:
        raise InventoryOperationError(
            f"Sub-location {sub_location_id} does not exist or is inactive."
        )
    location = session.scalars(
        select(Location.id).where(
            Location.id == sub_location.location_id,
            Location.is_active.is_(True),
        )
        .with_for_update()
    ).first()
    if location is None:
        raise InventoryOperationError(
            f"The location for sub-location {sub_location_id} is inactive."
        )
    if (
        sub_location.kind == "USER"
        and session.scalars(
            select(User.user_code).where(
                User.user_code == sub_location.user_code,
                User.is_active.is_(True),
            )
        ).first()
        is None
    ):
        raise InventoryOperationError(
            "The location user does not exist or is inactive."
        )
    return sub_location, _lock_accepted_types(session, sub_location_id)


def _lock_accepted_types(
    session: Session,
    sub_location_id: int,
) -> set[str]:
    return set(
        session.scalars(
            select(SubLocationLocationType.location_type)
            .where(
                SubLocationLocationType.sub_location_id
                == sub_location_id
            )
            .with_for_update()
        ).all()
    )


def _lock_bottle(session: Session, bottle_id: str) -> Bottle:
    bottle_id = normalize_scanned_barcode(bottle_id)
    bottle = session.scalars(
        select(Bottle)
        .where(Bottle.bottle_id == bottle_id)
        .with_for_update()
    ).first()
    if bottle is None:
        raise InventoryOperationError(
            f"Bottle {bottle_id!r} was not found."
        )
    return bottle


def _validate_new_barcodes(
    session: Session,
    values: list[str],
) -> list[str]:
    barcodes = [_validate_new_barcode(value) for value in values]
    folded = [barcode.casefold() for barcode in barcodes]
    if len(set(folded)) != len(folded):
        raise InventoryOperationError(
            "Every bottle in the request must have a unique barcode."
        )
    existing = session.scalars(
        select(Bottle.bottle_id).where(
            func.lower(Bottle.bottle_id).in_(folded)
        )
    ).first()
    if existing is not None:
        raise InventoryOperationError(
            f"Bottle barcode {existing!r} already exists."
        )
    return barcodes


def _generate_bottle_id(session: Session) -> str:
    compact_ids = session.scalars(
        select(Bottle.bottle_id).where(Bottle.bottle_id.like("B_____"))
    ).all()
    used_numbers = {
        int(bottle_id[1:])
        for bottle_id in compact_ids
        if len(bottle_id) == 6
        and bottle_id.startswith("B")
        and bottle_id[1:].isdigit()
    }
    start = (max(used_numbers) + 1) if used_numbers else 1
    candidates = chain(
        range(start, 100_000),
        range(1, start),
    )
    for number in candidates:
        candidate = f"B{number:05d}"
        if number not in used_numbers:
            return candidate
    raise InventoryOperationError(
        "No unused short bottle IDs remain."
    )


def _validate_barcode_available(
    session: Session,
    barcode: str,
) -> None:
    existing = session.scalars(
        select(Bottle.bottle_id).where(
            func.lower(Bottle.bottle_id) == barcode.casefold()
        )
    ).first()
    if existing is not None:
        raise InventoryOperationError(
            f"Bottle barcode {existing!r} already exists."
        )


def _validate_new_barcode(value: str) -> str:
    barcode = value.strip()
    if not barcode:
        raise InventoryOperationError("A bottle barcode is required.")
    if barcode.casefold().startswith("tmp-"):
        raise InventoryOperationError(
            "Temporary candidate IDs cannot be used as live bottle keys."
        )
    if len(barcode) > 6:
        raise InventoryOperationError(
            "Bottle barcodes cannot be longer than 6 characters."
        )
    return barcode


def _staged_destination(
    session: Session,
    raw: dict[str, Any],
) -> SubLocation:
    user_values = {
        key: str(value) if value is not None else ""
        for key, value in raw.items()
    }
    required_user_fields = {
        "floor",
        "Room",
        "RoomBarcodeId",
        "Storage",
        "StorageBarcodeId",
    }
    if not required_user_fields.issubset(user_values):
        raise InventoryOperationError(
            "The staging row is missing location source fields."
        )
    user_code = user_code_for_row(user_values)
    if user_code:
        destination_id = session.scalar(
            select(SubLocation.id).where(
                SubLocation.kind == "USER",
                SubLocation.user_code == user_code,
                SubLocation.is_active.is_(True),
            )
        )
    else:
        storage_id = _raw_int(raw, "Storageid")
        room_id = _raw_int(raw, "Roomid")
        if storage_id is not None:
            destination_id = session.scalar(
                select(SubLocation.id).where(
                    SubLocation.kind == "STORAGE",
                    SubLocation.source_storage_id == storage_id,
                    SubLocation.is_active.is_(True),
                )
            )
        elif room_id is not None:
            destination_id = session.scalar(
                select(SubLocation.id).where(
                    SubLocation.kind == "ROOM",
                    SubLocation.source_room_id == room_id,
                    SubLocation.is_active.is_(True),
                )
            )
        else:
            destination_id = None
    if destination_id is None:
        raise InventoryOperationError(
            "The staging row source location no longer exists."
        )
    destination, _ = _lock_sub_location(session, int(destination_id))
    return destination


def _staged_location_type(
    session: Session,
    *,
    raw: dict[str, Any],
    requested: str | None,
    destination: SubLocation,
    accepted_types: set[str],
) -> str | None:
    requested_type = requested.strip() if requested is not None else None
    source_label = _raw_text(raw, "Egenskap")
    mapped = (
        LOCATION_TYPE_VALUES[source_label][0]
        if source_label in LOCATION_TYPE_VALUES
        else None
    )
    location_type = requested_type or mapped
    if location_type is not None:
        _require_active_location_type(session, location_type)
        if (
            destination.kind != "USER"
            and location_type not in accepted_types
        ):
            raise InventoryOperationError(
                f"The source location does not accept "
                f"location_type {location_type!r}."
            )
        return location_type
    if destination.kind != "USER" and len(accepted_types) == 1:
        return next(iter(accepted_types))
    return None


def _staged_supplier_id(
    session: Session,
    raw: dict[str, Any],
) -> int | None:
    source_supplier_id = _raw_int(raw, "Supplierid")
    if source_supplier_id is None:
        return None
    supplier_id = session.scalar(
        select(Supplier.id).where(
            Supplier.source_supplier_id == source_supplier_id,
            Supplier.is_active.is_(True),
        )
    )
    if supplier_id is None:
        raise InventoryOperationError(
            f"The staging row supplier {source_supplier_id} no longer exists."
        )
    return int(supplier_id)


def _staged_discard_reason(raw: dict[str, Any]) -> str | None:
    has_transaction = _raw_date(raw, "Discarded") is not None
    has_registration = _raw_date(raw, "kasserad") is not None
    if has_transaction and has_registration:
        return "Imported source Discarded and kasserad dates."
    if has_transaction:
        return "Imported source Discarded date."
    if has_registration:
        return "Imported source kasserad date."
    return None


def _raw_text(raw: dict[str, Any], field: str) -> str | None:
    value = raw.get(field)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _raw_int(raw: dict[str, Any], field: str) -> int | None:
    value = _raw_text(raw, field)
    if value is None:
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise InventoryOperationError(
            f"Staged field {field} contains an invalid integer."
        ) from exc


def _raw_decimal(raw: dict[str, Any], field: str) -> Decimal | None:
    value = _raw_text(raw, field)
    if value is None:
        return None
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise InventoryOperationError(
            f"Staged field {field} contains an invalid decimal."
        ) from exc


def _raw_date(raw: dict[str, Any], field: str) -> date | None:
    value = _raw_text(raw, field)
    if value is None or value == "0":
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise InventoryOperationError(
            f"Staged field {field} contains an invalid date."
        ) from exc


def _required_text(value: str, label: str) -> str:
    text = value.strip()
    if not text:
        raise InventoryOperationError(f"{label} is required.")
    return text


def _commit_mutation(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise InventoryOperationError(
            "The inventory operation conflicts with an existing database "
            "record."
        ) from exc


def _flush_structure_mutation(session: Session) -> None:
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise StructureOperationError(
            "The structure could not be stored because it conflicts with "
            "an existing database record."
        ) from exc


def _flush_mutation(session: Session) -> None:
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise InventoryOperationError(
            "The inventory operation conflicts with an existing database "
            "record."
        ) from exc


def _bottle_mutation_response(
    session: Session,
    bottle_id: str,
    event_id: int,
) -> BottleMutationResponse:
    event = session.get(BottleEvent, event_id)
    if event is None:
        raise RuntimeError(
            f"Committed bottle event {event_id} could not be reloaded."
        )
    actor_display_name = (
        session.scalar(
            select(User.display_name).where(
                User.user_code == event.actor_user_code
            )
        )
        if event.actor_user_code is not None
        else None
    )
    return BottleMutationResponse(
        bottle=get_bottle(session, bottle_id),
        event=_bottle_event_read(event, actor_display_name),
    )


def _bottle_event_read(
    event: BottleEvent,
    actor_display_name: str | None,
) -> BottleEventRead:
    return BottleEventRead.model_validate(event).model_copy(
        update={"actor_user_display_name": actor_display_name}
    )


def _move_with_connection(
    session: Session,
    **kwargs,
) -> BottleMoveResult:
    return move_bottle(session.connection(), **kwargs)


def _created_by_user_code():
    return (
        select(BottleEvent.actor_user_code)
        .where(
            BottleEvent.bottle_id == Bottle.bottle_id,
            BottleEvent.event_type == "REGISTERED",
            BottleEvent.actor_user_code.is_not(None),
        )
        .order_by(BottleEvent.occurred_at, BottleEvent.id)
        .limit(1)
        .correlate(Bottle)
        .scalar_subquery()
    )


def _count(session: Session, query: Select) -> int:
    count_query = select(func.count()).select_from(query.order_by(None).subquery())
    return int(session.scalar(count_query) or 0)


def _orm_values(model: Any) -> dict[str, Any]:
    return {
        column.name: getattr(model, column.name)
        for column in model.__table__.columns
    }
