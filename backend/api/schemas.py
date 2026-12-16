from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Generic, Literal, TypeVar

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator


ResponseItem = TypeVar("ResponseItem")
StructureStatus = Literal[
    "UNPROCESSED", "VALID", "INVALID", "UNSUPPORTED", "MISSING"
]


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class Page(ApiModel, Generic[ResponseItem]):
    items: list[ResponseItem]
    total: int
    limit: int
    offset: int


class HealthResponse(ApiModel):
    status: Literal["ok"]
    database: Literal["ok"]
    environment: str


class PrincipalResponse(ApiModel):
    user_code: str
    role: Literal["READER", "ADMIN", "SUPERUSER"]


class LoginRequest(ApiModel):
    username: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=1, max_length=512)


class LoginResponse(ApiModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user_code: str
    role: Literal["READER", "ADMIN", "SUPERUSER"]


class LabelPrintResponse(ApiModel):
    label_type: Literal["BOTTLE", "SUBLOCATION"]
    barcode: str
    short_text: str
    printer: str


class CompoundBottleRead(ApiModel):
    bottle_id: str
    sub_location_name: str


class CompoundRead(ApiModel):
    cims_id: int
    name_prefix: str | None
    name: str
    cas_number: str | None
    ec_number: str | None
    reach_number: str | None
    index_number: str | None
    internal_references: str | None
    molecular_formula: str | None
    molecular_weight: Decimal | None
    monoisotopic_mass: Decimal | None
    bottle_count: int
    bottle_locations: list[CompoundBottleRead] = Field(default_factory=list)
    structure_status: StructureStatus
    source_smiles: str | None
    canonical_smiles: str | None
    inchikey: str | None
    structure_parse_error: str | None
    structure_image_url: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CompoundStructureWrite(ApiModel):
    source_smiles: str = Field(min_length=1, max_length=20_000)


class RegisterCompoundStructureRequest(ApiModel):
    name: str = Field(min_length=1, max_length=512)
    name_prefix: str | None = Field(default=None, max_length=256)
    cas_number: str | None = Field(default=None, max_length=64)
    ec_number: str | None = Field(default=None, max_length=64)
    reach_number: str | None = Field(default=None, max_length=128)
    index_number: str | None = Field(default=None, max_length=64)
    internal_references: str | None = Field(
        default=None,
        max_length=20_000,
    )
    source_smiles: str = Field(min_length=1, max_length=20_000)


class StructureSearchRequest(ApiModel):
    source_smiles: str = Field(min_length=1, max_length=20_000)
    source_molfile: str | None = Field(default=None, max_length=100_000)
    mode: Literal["EXACT", "SUBSTRUCTURE", "SIMILARITY"] = "SUBSTRUCTURE"
    threshold: float = Field(default=0.7, ge=0, le=1)
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class StructureSearchResultRead(CompoundRead):
    score: float | None


class StructureSearchResponse(Page[StructureSearchResultRead]):
    mode: Literal["EXACT", "SUBSTRUCTURE", "SIMILARITY"]
    query_canonical_smiles: str
    query_smarts: str | None = None
    threshold: float


class LocationTypeRead(ApiModel):
    code: str
    display_name: str
    source_label_sv: str | None
    is_active: bool


class LocationRead(ApiModel):
    id: int
    department_id: int
    source_room_id: int | None
    source_room_barcode: str | None
    name: str
    room_database: str | None
    directory_path: str | None
    property_name: str | None
    building: str | None
    floor: str | None
    kind: Literal["ROOM", "USER_HUB"]
    is_active: bool


class SubLocationRead(ApiModel):
    id: int
    location_id: int
    name: str
    kind: Literal["ROOM", "STORAGE", "USER"]
    source_storage_id: int | None
    source_room_id: int | None
    barcode: str | None
    user_code: str | None
    scanner_label: str | None
    accepted_location_types: list[str]
    is_active: bool


class UserRead(ApiModel):
    user_code: str
    display_name: str
    email: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserCreateRequest(ApiModel):
    display_name: str = Field(min_length=1, max_length=160)
    email: str | None = Field(default=None, max_length=255)


class UserStatusUpdateRequest(ApiModel):
    is_active: bool


class InventoryRegistrationCreate(ApiModel):
    department_id: int = Field(gt=0)
    home_sub_location_id: int = Field(gt=0)
    local_name: str | None = Field(default=None, max_length=1024)
    comment_text: str | None = Field(default=None, max_length=20_000)
    max_stored_quantity_value: Decimal | None = Field(default=None, ge=0)
    max_stored_quantity_unit: str | None = Field(
        default=None,
        max_length=20,
    )

    @model_validator(mode="after")
    def validate_max_quantity_pair(self) -> InventoryRegistrationCreate:
        has_value = self.max_stored_quantity_value is not None
        has_unit = self.max_stored_quantity_unit is not None
        if has_value != has_unit:
            raise ValueError(
                "max_stored_quantity_value and "
                "max_stored_quantity_unit must be supplied together."
            )
        return self


class InventoryRegistrationRead(ApiModel):
    id: int
    cims_id: int
    source_year: int | None
    source_inventory_id: int | None
    department_id: int
    department_name: str
    home_sub_location_id: int
    home_sub_location_name: str
    local_name: str | None
    comment_text: str | None
    max_stored_quantity_value: Decimal | None
    max_stored_quantity_unit: str | None
    discarded_at: date | None
    bottle_count: int
    created_at: datetime
    updated_at: datetime


class BottleCreate(ApiModel):
    bottle_id: str = Field(min_length=1, max_length=6)
    sub_location_id: int = Field(gt=0)
    location_type: str = Field(min_length=1, max_length=48)
    quantity_value: Decimal | None = Field(default=None, ge=0)
    quantity_unit: str | None = Field(default=None, max_length=20)
    item_count: int | None = Field(default=None, ge=0)
    supplier_id: int | None = Field(default=None, gt=0)
    purchaser_reference: str | None = Field(default=None, max_length=255)
    article_number: str | None = Field(default=None, max_length=255)
    concentration: str | None = Field(default=None, max_length=255)
    package_size: str | None = Field(default=None, max_length=128)
    package_unit: str | None = Field(default=None, max_length=32)
    quality: str | None = Field(default=None, max_length=255)
    batch_number: str | None = Field(default=None, max_length=255)
    expiry_date: date | None = None
    free_text: str | None = Field(default=None, max_length=20_000)
    import_country: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def validate_quantity_pair(self) -> BottleCreate:
        has_value = self.quantity_value is not None
        has_unit = self.quantity_unit is not None
        if has_value != has_unit:
            raise ValueError(
                "quantity_value and quantity_unit must be supplied together."
            )
        return self


class RegisterCompoundRequest(ApiModel):
    name: str = Field(min_length=1, max_length=512)
    name_prefix: str | None = Field(default=None, max_length=256)
    cas_number: str | None = Field(default=None, max_length=64)
    ec_number: str | None = Field(default=None, max_length=64)
    reach_number: str | None = Field(default=None, max_length=128)
    index_number: str | None = Field(default=None, max_length=64)
    internal_references: str | None = Field(default=None, max_length=20_000)
    molecular_weight: Decimal | None = Field(default=None, ge=0)
    registration: InventoryRegistrationCreate
    bottles: list[BottleCreate] = Field(min_length=1, max_length=100)


class AddBottlesRequest(ApiModel):
    inventory_registration_id: int = Field(gt=0)
    bottles: list[BottleCreate] = Field(min_length=1, max_length=100)


class CloneBottleRequest(ApiModel):
    registered_by_user_code: str = Field(min_length=1, max_length=32)
    location_type: str | None = Field(default=None, max_length=48)
    quantity_value: Decimal | None = Field(default=None, ge=0)
    quantity_unit: str | None = Field(default=None, max_length=20)
    item_count: int | None = Field(default=None, ge=0)
    supplier_id: int | None = Field(default=None, gt=0)
    purchaser_reference: str | None = Field(default=None, max_length=255)
    article_number: str | None = Field(default=None, max_length=255)
    concentration: str | None = Field(default=None, max_length=255)
    package_size: str | None = Field(default=None, max_length=128)
    package_unit: str | None = Field(default=None, max_length=32)
    quality: str | None = Field(default=None, max_length=255)
    batch_number: str | None = Field(default=None, max_length=255)
    expiry_raw: str | None = Field(default=None, max_length=80)
    expiry_date: date | None = None
    free_text: str | None = Field(default=None, max_length=20_000)
    import_country: str | None = Field(default=None, max_length=128)


class CloneBottlePreview(ApiModel):
    new_bottle_id: str


class RegisterInventoryResponse(ApiModel):
    cims_id: int
    inventory_registration_id: int
    bottle_ids: list[str]


class BottleRead(ApiModel):
    bottle_id: str
    created_by_user_code: str | None = None
    cims_id: int
    compound_name: str
    structure_status: StructureStatus = "MISSING"
    inventory_registration_id: int
    sub_location_id: int
    sub_location_name: str
    sub_location_kind: Literal["ROOM", "STORAGE", "USER"]
    sub_location_barcode: str | None
    sub_location_scanner_label: str | None
    location_type: str | None
    quantity_value: Decimal | None
    quantity_unit: str | None
    normalized_quantity_value: Decimal | None
    normalized_quantity_unit: str | None
    item_count: int | None
    supplier_id: int | None
    supplier_name: str | None
    purchaser_reference: str | None
    article_number: str | None
    concentration: str | None
    package_size: str | None
    package_unit: str | None
    quality: str | None
    batch_number: str | None
    expiry_raw: str | None
    expiry_date: date | None
    free_text: str | None
    import_country: str | None
    status: Literal["AVAILABLE", "CHECKED_OUT", "DISCARDED", "MISSING"]
    is_placeholder_id: bool
    discarded_at: date | None
    discard_reason: str | None
    location_id: int | None
    location_name: str | None
    user_code: str | None
    source_year: int | None
    source_inventory_id: int | None
    department_id: int | None
    department_name: str | None
    registration_local_name: str | None
    registration_comment: str | None
    created_at: datetime
    updated_at: datetime


class BottleEventRead(ApiModel):
    id: int
    bottle_id: str
    event_type: Literal[
        "IMPORTED",
        "REGISTERED",
        "CHECKED_OUT",
        "CHECKED_IN",
        "DISCARDED",
        "RESTORED",
        "MOVED",
        "QUANTITY_ADJUSTED",
        "COMMENTED",
        "BARCODE_REPLACED",
        "LOCATION_TYPE_CHANGED",
    ]
    actor_user_code: str | None
    actor_user_display_name: str | None = None
    from_sub_location_id: int | None
    to_sub_location_id: int | None
    previous_status: str | None
    new_status: str | None
    previous_location_type: str | None
    new_location_type: str | None
    quantity_delta: Decimal | None
    note: str | None
    occurred_at: datetime


class MoveBottleRequest(ApiModel):
    destination_id: int = Field(gt=0)
    requested_location_type: str | None = Field(
        default=None,
        min_length=1,
        max_length=48,
    )


class CheckoutBottleRequest(ApiModel):
    destination_id: int = Field(gt=0)


class BottleMoveResponse(ApiModel):
    bottle_id: str
    from_sub_location_id: int
    to_sub_location_id: int
    previous_location_type: str | None
    new_location_type: str | None
    location_type_was_assigned: bool


class DiscardBottleRequest(ApiModel):
    actor_user_code: str = Field(
        min_length=1,
        max_length=32,
        validation_alias=AliasChoices(
            "actor_user_code",
            "discarded_by_user_code",
            "user_code",
        ),
    )
    reason: str = Field(min_length=1, max_length=20_000)


class RestoreBottleRequest(ApiModel):
    reason: str = Field(min_length=1, max_length=20_000)


class AdjustBottleQuantityRequest(ApiModel):
    quantity_value: Decimal = Field(ge=0)
    quantity_unit: str | None = Field(default=None, min_length=1, max_length=20)
    reason: str = Field(min_length=1, max_length=20_000)


class ChangeBottleLocationTypeRequest(ApiModel):
    location_type: str = Field(min_length=1, max_length=48)
    reason: str = Field(min_length=1, max_length=20_000)


class CompleteStagedBottleRequest(ApiModel):
    bottle_id: str = Field(min_length=1, max_length=64)
    location_type: str | None = Field(
        default=None,
        min_length=1,
        max_length=48,
    )


class BottleMutationResponse(ApiModel):
    bottle: BottleRead
    event: BottleEventRead


class StagedBottleRead(ApiModel):
    id: int
    import_batch_id: int
    source_row_number: int
    source_year: int | None
    source_inventory_id: int | None
    source_transaction_id: int | None
    source_record_type: str | None
    candidate_bottle_id: str | None
    cims_id: int | None
    compound_name: str | None
    inventory_registration_id: int | None
    validation_status: Literal[
        "PENDING", "VALID", "WARNING", "ERROR", "IMPORTED", "SKIPPED"
    ]
    validation_messages: list[dict[str, Any]] | None
    raw_row: dict[str, Any]
    created_at: datetime


class DepartmentRead(ApiModel):
    id: int
    source_org_id: int | None
    name: str
    business_area: str | None


class SupplierRead(ApiModel):
    id: int
    source_supplier_id: int | None
    name: str | None


class BottleFilterOptionsRead(ApiModel):
    departments: list[DepartmentRead]
    suppliers: list[SupplierRead]
    units: list[str]


class DataQualitySummaryRead(ApiModel):
    missing_barcode: int
    missing_structure: int
    no_storage_barcode: int
    unclassified_location_type: int
    unresolved_user_aliases: int
    staged_bottles: int


class DataQualityAliasRead(ApiModel):
    code: str
    configured_name: str
    source_names: list[str]


class DataQualityRead(ApiModel):
    summary: DataQualitySummaryRead
    aliases: list[DataQualityAliasRead]
