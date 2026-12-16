from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CHAR,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    JSON,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.mysql import BIGINT, INTEGER, SMALLINT
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


UnsignedBigInt = (
    BigInteger()
    .with_variant(BIGINT(unsigned=True), "mysql")
    .with_variant(Integer, "sqlite")
)
UnsignedInt = (
    Integer()
    .with_variant(INTEGER(unsigned=True), "mysql")
    .with_variant(Integer, "sqlite")
)
UnsignedSmallInt = (
    SmallInteger()
    .with_variant(SMALLINT(unsigned=True), "mysql")
    .with_variant(Integer, "sqlite")
)

TABLE_OPTIONS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_0900_ai_ci",
}


class Base(DeclarativeBase):
    pass


def created_at_column() -> Mapped[datetime]:
    return mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


def updated_at_column() -> Mapped[datetime]:
    return mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=func.current_timestamp(),
    )


def cims_enum(*values: str) -> Enum:
    return Enum(
        *values,
        native_enum=True,
        create_constraint=False,
        validate_strings=True,
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_display_name", "display_name"),
        TABLE_OPTIONS,
    )

    user_code: Mapped[str] = mapped_column(
        String(32), primary_key=True
    )
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint(
            "source_org_id", name="uq_departments_source_org_id"
        ),
        UniqueConstraint("name", name="uq_departments_name"),
        TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(
        UnsignedBigInt, primary_key=True, autoincrement=True
    )
    source_org_id: Mapped[int | None] = mapped_column(UnsignedBigInt)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    business_area: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint(
            "source_supplier_id", name="uq_suppliers_source_supplier_id"
        ),
        Index("ix_suppliers_name", "name"),
        TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(
        UnsignedBigInt, primary_key=True, autoincrement=True
    )
    source_supplier_id: Mapped[int | None] = mapped_column(UnsignedBigInt)
    name: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (
        UniqueConstraint(
            "source_room_id", name="uq_locations_source_room_id"
        ),
        UniqueConstraint(
            "source_room_barcode", name="uq_locations_source_room_barcode"
        ),
        UniqueConstraint(
            "department_id", "name", name="uq_locations_department_name"
        ),
        Index("ix_locations_department_floor", "department_id", "floor"),
        CheckConstraint(
            "kind <> 'USER_HUB' OR "
            "(source_room_id IS NULL AND source_room_barcode IS NULL)",
            name="chk_locations_user_hub",
        ),
        TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(
        UnsignedBigInt, primary_key=True, autoincrement=True
    )
    department_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "departments.id", onupdate="CASCADE", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    source_room_id: Mapped[int | None] = mapped_column(UnsignedBigInt)
    source_room_barcode: Mapped[str | None] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    room_database: Mapped[str | None] = mapped_column(String(64))
    directory_path: Mapped[str | None] = mapped_column(String(255))
    property_name: Mapped[str | None] = mapped_column(String(255))
    building: Mapped[str | None] = mapped_column(String(255))
    floor: Mapped[str | None] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(
        cims_enum("ROOM", "USER_HUB"),
        nullable=False,
        default="ROOM",
        server_default=text("'ROOM'"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    department: Mapped[Department] = relationship()


class LocationType(Base):
    __tablename__ = "location_types"
    __table_args__ = (
        UniqueConstraint(
            "source_label_sv", name="uq_location_types_source_label_sv"
        ),
        TABLE_OPTIONS,
    )

    code: Mapped[str] = mapped_column(String(48), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    source_label_sv: Mapped[str | None] = mapped_column(String(128))
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )


class SubLocation(Base):
    __tablename__ = "sub_locations"
    __table_args__ = (
        UniqueConstraint(
            "source_storage_id",
            name="uq_sub_locations_source_storage_id",
        ),
        UniqueConstraint(
            "source_room_id", name="uq_sub_locations_source_room_id"
        ),
        UniqueConstraint("barcode", name="uq_sub_locations_barcode"),
        UniqueConstraint("user_code", name="uq_sub_locations_user_code"),
        Index("ix_sub_locations_location_kind", "location_id", "kind"),
        CheckConstraint(
            "(kind = 'USER' AND user_code IS NOT NULL "
            "AND NOT (source_storage_id IS NOT NULL "
            "AND source_room_id IS NOT NULL)) OR "
            "(kind = 'STORAGE' AND user_code IS NULL "
            "AND source_room_id IS NULL) OR "
            "(kind = 'ROOM' AND user_code IS NULL "
            "AND source_storage_id IS NULL "
            "AND source_room_id IS NOT NULL)",
            name="chk_sub_locations_kind",
        ),
        CheckConstraint(
            "kind <> 'USER' OR (barcode IS NOT NULL AND barcode = user_code)",
            name="chk_sub_locations_user_barcode",
        ),
        TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(
        UnsignedBigInt, primary_key=True, autoincrement=True
    )
    location_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "locations.id", onupdate="CASCADE", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    kind: Mapped[str] = mapped_column(
        cims_enum("ROOM", "STORAGE", "USER"), nullable=False
    )
    source_storage_id: Mapped[int | None] = mapped_column(UnsignedBigInt)
    source_room_id: Mapped[int | None] = mapped_column(UnsignedBigInt)
    barcode: Mapped[str | None] = mapped_column(String(64))
    user_code: Mapped[str | None] = mapped_column(
        String(32),
        ForeignKey(
            "users.user_code", onupdate="RESTRICT", ondelete="RESTRICT"
        ),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    location: Mapped[Location] = relationship()
    user: Mapped[User | None] = relationship()
    accepted_types: Mapped[list[SubLocationLocationType]] = relationship(
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @property
    def scanner_label(self) -> str | None:
        if self.barcode:
            return self.barcode
        if self.source_storage_id is not None:
            return str(self.source_storage_id)
        return None

    @property
    def display_name(self) -> str:
        if self.kind == "USER" and self.user is not None:
            return self.user.display_name
        return self.name

    @property
    def accepted_location_types(self) -> list[str]:
        return sorted(item.location_type for item in self.accepted_types)


class SubLocationLocationType(Base):
    __tablename__ = "sub_location_location_types"
    __table_args__ = (
        Index(
            "ix_sub_location_location_types_type",
            "location_type",
        ),
        TABLE_OPTIONS,
    )

    sub_location_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "sub_locations.id", onupdate="CASCADE", ondelete="RESTRICT"
        ),
        primary_key=True,
    )
    location_type: Mapped[str] = mapped_column(
        String(48),
        ForeignKey(
            "location_types.code",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        primary_key=True,
    )
    created_at: Mapped[datetime] = created_at_column()


class Compound(Base):
    __tablename__ = "compound"
    __table_args__ = (
        Index("ix_compound_name", "name", mysql_length=191),
        Index("ix_compound_cas", "cas_number"),
        Index("ix_compound_ec", "ec_number"),
        Index("ix_compound_reach", "reach_number"),
        TABLE_OPTIONS,
    )

    cims_id: Mapped[int] = mapped_column(
        UnsignedBigInt, primary_key=True, autoincrement=True
    )
    name_prefix: Mapped[str | None] = mapped_column(String(256))
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    cas_number: Mapped[str | None] = mapped_column(String(64))
    ec_number: Mapped[str | None] = mapped_column(String(64))
    reach_number: Mapped[str | None] = mapped_column(String(128))
    index_number: Mapped[str | None] = mapped_column(String(64))
    internal_references: Mapped[str | None] = mapped_column(Text)
    molecular_formula: Mapped[str | None] = mapped_column(String(128))
    molecular_weight: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    monoisotopic_mass: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 9)
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    @property
    def display_name(self) -> str:
        return f"{self.name_prefix or ''}{self.name}"


class CompoundStructure(Base):
    __tablename__ = "compound_structures"
    __table_args__ = (
        Index("ix_compound_structures_inchikey", "inchikey"),
        TABLE_OPTIONS,
    )

    cims_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "compound.cims_id", onupdate="CASCADE", ondelete="CASCADE"
        ),
        primary_key=True,
    )
    source_smiles: Mapped[str | None] = mapped_column(Text)
    canonical_smiles: Mapped[str | None] = mapped_column(Text)
    inchi: Mapped[str | None] = mapped_column(Text)
    inchikey: Mapped[str | None] = mapped_column(CHAR(27))
    fingerprint_algorithm: Mapped[str | None] = mapped_column(String(48))
    fingerprint_bits: Mapped[int | None] = mapped_column(UnsignedSmallInt)
    fingerprint_blob: Mapped[bytes | None] = mapped_column(LargeBinary)
    parse_status: Mapped[str] = mapped_column(
        cims_enum("UNPROCESSED", "VALID", "INVALID", "UNSUPPORTED"),
        nullable=False,
        default="UNPROCESSED",
        server_default=text("'UNPROCESSED'"),
    )
    parse_error: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = updated_at_column()


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        UniqueConstraint("file_sha256", name="uq_import_batches_sha256"),
        Index("ix_import_batches_source_year", "source_year"),
        TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(
        UnsignedBigInt, primary_key=True, autoincrement=True
    )
    source_file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_file_type: Mapped[str] = mapped_column(
        cims_enum("CSV", "XLSX", "OTHER"), nullable=False
    )
    file_sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    character_set: Mapped[str | None] = mapped_column(String(48))
    delimiter_char: Mapped[str | None] = mapped_column(String(4))
    sheet_name: Mapped[str | None] = mapped_column(String(128))
    source_year: Mapped[int | None] = mapped_column(UnsignedSmallInt)
    status: Mapped[str] = mapped_column(
        cims_enum(
            "UPLOADED",
            "VALIDATING",
            "VALIDATED",
            "IMPORTED",
            "PARTIAL",
            "FAILED",
        ),
        nullable=False,
        default="UPLOADED",
        server_default=text("'UPLOADED'"),
    )
    uploaded_by_user_code: Mapped[str | None] = mapped_column(
        String(32),
        ForeignKey(
            "users.user_code", onupdate="CASCADE", ondelete="SET NULL"
        ),
    )
    total_rows: Mapped[int] = mapped_column(
        UnsignedInt, nullable=False, default=0, server_default=text("0")
    )
    valid_rows: Mapped[int] = mapped_column(
        UnsignedInt, nullable=False, default=0, server_default=text("0")
    )
    warning_rows: Mapped[int] = mapped_column(
        UnsignedInt, nullable=False, default=0, server_default=text("0")
    )
    error_rows: Mapped[int] = mapped_column(
        UnsignedInt, nullable=False, default=0, server_default=text("0")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = created_at_column()


class InventoryRegistration(Base):
    __tablename__ = "inventory_registrations"
    __table_args__ = (
        UniqueConstraint(
            "source_year",
            "source_inventory_id",
            name="uq_inventory_registrations_source",
        ),
        Index("ix_inventory_registrations_compound", "cims_id"),
        Index(
            "ix_inventory_registrations_department_home",
            "department_id",
            "home_sub_location_id",
        ),
        CheckConstraint(
            "(source_year IS NULL AND source_inventory_id IS NULL) OR "
            "(source_year IS NOT NULL AND source_inventory_id IS NOT NULL)",
            name="chk_inventory_registrations_source",
        ),
        CheckConstraint(
            "(max_stored_quantity_value IS NULL "
            "AND max_stored_quantity_unit IS NULL) OR "
            "(max_stored_quantity_value IS NOT NULL "
            "AND max_stored_quantity_value >= 0 "
            "AND max_stored_quantity_unit IS NOT NULL)",
            name="chk_inventory_registrations_max_quantity",
        ),
        TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(
        UnsignedBigInt, primary_key=True, autoincrement=True
    )
    source_year: Mapped[int | None] = mapped_column(UnsignedSmallInt)
    source_inventory_id: Mapped[int | None] = mapped_column(UnsignedBigInt)
    cims_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "compound.cims_id", onupdate="CASCADE", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    department_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "departments.id", onupdate="CASCADE", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    home_sub_location_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "sub_locations.id", onupdate="CASCADE", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    local_name: Mapped[str | None] = mapped_column(String(1024))
    comment_text: Mapped[str | None] = mapped_column(Text)
    max_stored_quantity_value: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6)
    )
    max_stored_quantity_unit: Mapped[str | None] = mapped_column(String(20))
    discarded_at: Mapped[date | None] = mapped_column(Date)
    import_batch_id: Mapped[int | None] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "import_batches.id", onupdate="CASCADE", ondelete="SET NULL"
        ),
    )
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    compound: Mapped[Compound] = relationship()
    department: Mapped[Department] = relationship()
    home_sub_location: Mapped[SubLocation] = relationship()


class Bottle(Base):
    __tablename__ = "bottles"
    __table_args__ = (
        UniqueConstraint(
            "source_transaction_year",
            "source_transaction_id",
            name="uq_bottles_source_transaction",
        ),
        Index("ix_bottles_compound_status", "cims_id", "status"),
        Index("ix_bottles_registration", "inventory_registration_id"),
        Index("ix_bottles_sub_location_status", "sub_location_id", "status"),
        Index("ix_bottles_location_type", "location_type"),
        Index("ix_bottles_supplier", "supplier_id"),
        Index("ix_bottles_article_number", "article_number"),
        Index("ix_bottles_status", "status"),
        Index("ix_bottles_expiry_date", "expiry_date"),
        Index(
            "ix_bottles_import_row", "import_batch_id", "import_row_number"
        ),
        CheckConstraint(
            "(source_transaction_year IS NULL "
            "AND source_transaction_id IS NULL) OR "
            "(source_transaction_year IS NOT NULL "
            "AND source_transaction_id IS NOT NULL)",
            name="chk_bottles_source_transaction",
        ),
        CheckConstraint(
            "quantity_value IS NULL OR quantity_value >= 0",
            name="chk_bottles_quantity_nonnegative",
        ),
        CheckConstraint(
            "normalized_quantity_value IS NULL "
            "OR normalized_quantity_value >= 0",
            name="chk_bottles_normalized_quantity_nonnegative",
        ),
        CheckConstraint(
            "item_count IS NULL OR item_count >= 0",
            name="chk_bottles_item_count_nonnegative",
        ),
        CheckConstraint(
            "status <> 'DISCARDED' OR discarded_at IS NOT NULL",
            name="chk_bottles_discarded_date",
        ),
        CheckConstraint(
            "length(bottle_id) <= 6",
            name="chk_bottles_short_id",
        ),
        TABLE_OPTIONS,
    )

    bottle_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    cims_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "compound.cims_id", onupdate="CASCADE", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    inventory_registration_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "inventory_registrations.id",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    source_transaction_year: Mapped[int | None] = mapped_column(UnsignedSmallInt)
    source_transaction_id: Mapped[int | None] = mapped_column(UnsignedBigInt)
    source_record_type: Mapped[str | None] = mapped_column(String(80))
    sub_location_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "sub_locations.id", onupdate="CASCADE", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    location_type: Mapped[str | None] = mapped_column(
        String(48),
        ForeignKey(
            "location_types.code", onupdate="CASCADE", ondelete="RESTRICT"
        ),
    )
    quantity_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    quantity_unit: Mapped[str | None] = mapped_column(String(20))
    normalized_quantity_value: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 9)
    )
    normalized_quantity_unit: Mapped[str | None] = mapped_column(String(20))
    item_count: Mapped[int | None] = mapped_column(UnsignedInt)
    supplier_id: Mapped[int | None] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "suppliers.id", onupdate="CASCADE", ondelete="SET NULL"
        ),
    )
    purchaser_reference: Mapped[str | None] = mapped_column(String(255))
    article_number: Mapped[str | None] = mapped_column(String(255))
    concentration: Mapped[str | None] = mapped_column(String(255))
    package_size: Mapped[str | None] = mapped_column(String(128))
    package_unit: Mapped[str | None] = mapped_column(String(32))
    quality: Mapped[str | None] = mapped_column(String(255))
    batch_number: Mapped[str | None] = mapped_column(String(255))
    expiry_raw: Mapped[str | None] = mapped_column(String(80))
    expiry_date: Mapped[date | None] = mapped_column(Date)
    free_text: Mapped[str | None] = mapped_column(Text)
    import_country: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(
        cims_enum("AVAILABLE", "CHECKED_OUT", "DISCARDED", "MISSING"),
        nullable=False,
        default="AVAILABLE",
        server_default=text("'AVAILABLE'"),
    )
    is_placeholder_id: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    discarded_at: Mapped[date | None] = mapped_column(Date)
    discard_reason: Mapped[str | None] = mapped_column(Text)
    import_batch_id: Mapped[int | None] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "import_batches.id", onupdate="CASCADE", ondelete="SET NULL"
        ),
    )
    import_row_number: Mapped[int | None] = mapped_column(UnsignedInt)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    compound: Mapped[Compound] = relationship()
    inventory_registration: Mapped[InventoryRegistration] = relationship()
    sub_location: Mapped[SubLocation] = relationship()
    supplier: Mapped[Supplier | None] = relationship()

    @property
    def compound_name(self) -> str:
        return self.compound.display_name

    @property
    def sub_location_name(self) -> str:
        return self.sub_location.display_name

    @property
    def sub_location_kind(self) -> str:
        return self.sub_location.kind

    @property
    def sub_location_barcode(self) -> str | None:
        return self.sub_location.barcode

    @property
    def sub_location_scanner_label(self) -> str | None:
        return self.sub_location.scanner_label

    @property
    def supplier_name(self) -> str | None:
        return self.supplier.name if self.supplier else None

    @property
    def location_id(self) -> int | None:
        return self.sub_location.location_id

    @property
    def location_name(self) -> str | None:
        return self.sub_location.location.name

    @property
    def user_code(self) -> str | None:
        return self.sub_location.user_code

    @property
    def source_year(self) -> int | None:
        return self.inventory_registration.source_year

    @property
    def source_inventory_id(self) -> int | None:
        return self.inventory_registration.source_inventory_id

    @property
    def department_id(self) -> int | None:
        return self.inventory_registration.department_id

    @property
    def department_name(self) -> str | None:
        return self.inventory_registration.department.name

    @property
    def registration_local_name(self) -> str | None:
        return self.inventory_registration.local_name

    @property
    def registration_comment(self) -> str | None:
        return self.inventory_registration.comment_text


class BottleEvent(Base):
    __tablename__ = "bottle_events"
    __table_args__ = (
        Index("ix_bottle_events_bottle_time", "bottle_id", "occurred_at"),
        Index("ix_bottle_events_actor_time", "actor_user_code", "occurred_at"),
        TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(
        UnsignedBigInt, primary_key=True, autoincrement=True
    )
    bottle_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            "bottles.bottle_id", onupdate="CASCADE", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(
        cims_enum(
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
        ),
        nullable=False,
    )
    actor_user_code: Mapped[str | None] = mapped_column(
        String(32),
        ForeignKey(
            "users.user_code", onupdate="CASCADE", ondelete="SET NULL"
        ),
    )
    from_sub_location_id: Mapped[int | None] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "sub_locations.id", onupdate="CASCADE", ondelete="RESTRICT"
        ),
    )
    to_sub_location_id: Mapped[int | None] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "sub_locations.id", onupdate="CASCADE", ondelete="RESTRICT"
        ),
    )
    previous_status: Mapped[str | None] = mapped_column(
        cims_enum("AVAILABLE", "CHECKED_OUT", "DISCARDED", "MISSING")
    )
    new_status: Mapped[str | None] = mapped_column(
        cims_enum("AVAILABLE", "CHECKED_OUT", "DISCARDED", "MISSING")
    )
    previous_location_type: Mapped[str | None] = mapped_column(
        String(48),
        ForeignKey(
            "location_types.code", onupdate="CASCADE", ondelete="RESTRICT"
        ),
    )
    new_location_type: Mapped[str | None] = mapped_column(
        String(48),
        ForeignKey(
            "location_types.code", onupdate="CASCADE", ondelete="RESTRICT"
        ),
    )
    quantity_delta: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    note: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = created_at_column()


class ImportStagingRow(Base):
    __tablename__ = "import_staging_rows"
    __table_args__ = (
        UniqueConstraint(
            "import_batch_id",
            "source_row_number",
            name="uq_import_staging_batch_row",
        ),
        Index(
            "ix_import_staging_transaction",
            "source_transaction_id",
        ),
        Index("ix_import_staging_barcode", "source_barcode"),
        Index(
            "ix_import_staging_storage_barcode",
            "source_storage_barcode",
        ),
        Index("ix_import_staging_klara", "source_klara_id"),
        TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(
        UnsignedBigInt, primary_key=True, autoincrement=True
    )
    import_batch_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "import_batches.id", onupdate="CASCADE", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    source_row_number: Mapped[int] = mapped_column(UnsignedInt, nullable=False)
    source_year: Mapped[int | None] = mapped_column(UnsignedSmallInt)
    source_inventory_id: Mapped[int | None] = mapped_column(UnsignedBigInt)
    source_transaction_id: Mapped[int | None] = mapped_column(UnsignedBigInt)
    source_klara_id: Mapped[int | None] = mapped_column(UnsignedBigInt)
    source_barcode: Mapped[str | None] = mapped_column(String(64))
    source_storage_barcode: Mapped[str | None] = mapped_column(String(64))
    source_record_type: Mapped[str | None] = mapped_column(String(80))
    record_kind: Mapped[str] = mapped_column(
        cims_enum(
            "BOTTLE",
            "MAX_STORED",
            "ROOM_PLACEMENT",
            "STORAGE_PLACEMENT",
            "COMPOUND_ONLY",
            "UNKNOWN",
        ),
        nullable=False,
        default="UNKNOWN",
        server_default=text("'UNKNOWN'"),
    )
    raw_row: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    validation_status: Mapped[str] = mapped_column(
        cims_enum(
            "PENDING",
            "VALID",
            "WARNING",
            "ERROR",
            "IMPORTED",
            "SKIPPED",
        ),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )
    validation_messages: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON
    )
    cims_id: Mapped[int | None] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "compound.cims_id", onupdate="CASCADE", ondelete="SET NULL"
        ),
    )
    inventory_registration_id: Mapped[int | None] = mapped_column(
        UnsignedBigInt,
        ForeignKey(
            "inventory_registrations.id",
            onupdate="CASCADE",
            ondelete="SET NULL",
        ),
    )
    bottle_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey(
            "bottles.bottle_id", onupdate="CASCADE", ondelete="SET NULL"
        ),
    )
    created_at: Mapped[datetime] = created_at_column()
