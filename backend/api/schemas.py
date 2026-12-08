from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field


ResponseItem = TypeVar("ResponseItem")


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
    role: Literal["READER", "ADMIN"]


class LoginRequest(ApiModel):
    username: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=1, max_length=512)


class LoginResponse(ApiModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user_code: str
    role: Literal["READER", "ADMIN"]


class CompoundRead(ApiModel):
    cims_id: int
    name_prefix: str | None
    name: str
    cas_number: str | None
    ec_number: str | None
    reach_number: str | None
    index_number: str | None
    internal_references: str | None
    molecular_weight: Decimal | None
    bottle_count: int
    structure_status: Literal[
        "UNPROCESSED", "VALID", "INVALID", "UNSUPPORTED", "MISSING"
    ]
    source_smiles: str | None
    canonical_smiles: str | None
    inchikey: str | None
    structure_parse_error: str | None
    structure_image_url: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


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


class BottleRead(ApiModel):
    bottle_id: str
    cims_id: int
    compound_name: str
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


class BottleMoveResponse(ApiModel):
    bottle_id: str
    from_sub_location_id: int
    to_sub_location_id: int
    previous_location_type: str | None
    new_location_type: str | None
    location_type_was_assigned: bool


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
