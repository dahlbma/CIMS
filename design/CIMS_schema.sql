-- CIMS schema for MySQL 8.0+
--
-- Modeled on the actual KLARA export import/KLARA_2026-11-24_1023.xlsx
-- (Sheet1, 22 columns, 22,765 data rows, profiled 2026-11-30) and the user
-- list import/CIMS_users.txt. Read CIMS_implementation_plan_sample_refined.md
-- before loading data.
--
-- Key decisions:
--   * bottles.bottle_id  -- the old 'Streckkod' barcode is the primary key of
--     bottles. The 7 duplicated barcodes in the export are old-system
--     double-entries (user verification pending); the import keeps one bottle
--     per barcode. The 86 'Inventering' rows without a barcode get generated
--     placeholder ids ('TMP-00001', is_placeholder_id = 1) until real labels
--     are printed.
--   * compound.cims_id   -- the old 'KLARA id' value is carried over unchanged
--     as the compound's own primary key (CIMS_ID). Newly registered compounds
--     continue the AUTO_INCREMENT sequence above the highest imported value.
--   * locations          -- one table for both room locations and user
--     locations. In the old export 'Rum' holds either a room label
--     ('a5400-Org') or a person's display name; person names are mapped via
--     CIMS_users.txt to a user code ('r1699'), which becomes the label of a
--     USER location.
--   * Rows with Typ='Max lagrad mängd' (50 rows) and rows without Typ (98
--     rows) are not bottles; they update compound-level fields or create
--     compound-only records.

CREATE DATABASE IF NOT EXISTS CIMS
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;
USE CIMS;

-- CIMS users. The natural key is the code from the first column of
-- CIMS_users.txt (e.g. 'r1699'); the display name is the second column.
CREATE TABLE users (
    user_code VARCHAR(32) NOT NULL,
    display_name VARCHAR(160) NOT NULL,
    email VARCHAR(255) NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (user_code),
    KEY ix_users_display_name (display_name)
) ENGINE=InnoDB;

CREATE TABLE departments (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name VARCHAR(255) NOT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_departments_name (name)
) ENGINE=InnoDB;

-- One row per distinct storage place.
--   ROOM: label is the old 'Rum' room label (e.g. 'a5400-Org',
--         'On top of locker chem store').
--   USER: label equals the user code and user_code is set; used when a bottle
--         is "at" a person (old 'Rum' held the person's display name).
CREATE TABLE locations (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    label VARCHAR(128) NOT NULL,
    kind ENUM('ROOM', 'USER') NOT NULL DEFAULT 'ROOM',
    user_code VARCHAR(32) NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_locations_label (label),
    KEY ix_locations_user_code (user_code),
    CONSTRAINT chk_locations_kind_user
      CHECK ((kind = 'USER' AND user_code IS NOT NULL)
           OR (kind = 'ROOM' AND user_code IS NULL)),
    CONSTRAINT fk_locations_user
      FOREIGN KEY (user_code) REFERENCES users(user_code)
      ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

-- One row per compound (old KLARA catalogue entry). cims_id is seeded with
-- the old 'KLARA id' value; new compounds continue the auto-increment.
CREATE TABLE compound (
    cims_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name VARCHAR(512) NOT NULL,
    cas_number VARCHAR(32) NULL,
    ec_number VARCHAR(32) NULL,
    molecular_weight DECIMAL(16,6) NULL,
    max_stored_quantity_value DECIMAL(16,6) NULL,
    max_stored_quantity_unit VARCHAR(20) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (cims_id),
    KEY ix_compound_name (name(191)),
    KEY ix_compound_cas (cas_number),
    KEY ix_compound_ec (ec_number)
) ENGINE=InnoDB;

CREATE TABLE compound_structures (
    cims_id BIGINT UNSIGNED NOT NULL,
    source_smiles TEXT NULL,
    canonical_smiles TEXT NULL,
    inchi TEXT NULL,
    inchikey CHAR(27) NULL,
    fingerprint_algorithm VARCHAR(48) NULL,
    fingerprint_bits SMALLINT UNSIGNED NULL,
    fingerprint_blob BLOB NULL,
    parse_status ENUM('UNPROCESSED', 'VALID', 'INVALID', 'UNSUPPORTED') NOT NULL DEFAULT 'UNPROCESSED',
    parse_error TEXT NULL,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (cims_id),
    KEY ix_compound_structures_inchikey (inchikey),
    CONSTRAINT fk_compound_structures_compound
      FOREIGN KEY (cims_id) REFERENCES compound(cims_id)
      ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE import_batches (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    source_file_name VARCHAR(255) NOT NULL,
    file_sha256 CHAR(64) NOT NULL,
    sheet_name VARCHAR(128) NULL,
    status ENUM('UPLOADED', 'VALIDATING', 'VALIDATED', 'IMPORTED', 'PARTIAL', 'FAILED') NOT NULL DEFAULT 'UPLOADED',
    uploaded_by_user_code VARCHAR(32) NULL,
    total_rows INT UNSIGNED NOT NULL DEFAULT 0,
    valid_rows INT UNSIGNED NOT NULL DEFAULT 0,
    warning_rows INT UNSIGNED NOT NULL DEFAULT 0,
    error_rows INT UNSIGNED NOT NULL DEFAULT 0,
    started_at DATETIME NULL,
    completed_at DATETIME NULL,
    summary JSON NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_import_batches_sha256 (file_sha256),
    CONSTRAINT fk_import_batches_uploaded_by
      FOREIGN KEY (uploaded_by_user_code) REFERENCES users(user_code)
      ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB;

-- One row per physical bottle. bottle_id is the old 'Streckkod' barcode.
-- 'Bäst före' arrives verbatim in expiry_raw; expiry_date stays NULL until
-- KLARA's convention for the value '0' is confirmed (working assumption:
-- '0' means no expiry specified).
CREATE TABLE bottles (
    bottle_id VARCHAR(64) NOT NULL,
    cims_id BIGINT UNSIGNED NOT NULL,
    source_record_type VARCHAR(80) NULL,
    quantity_value DECIMAL(16,6) NULL,
    quantity_unit VARCHAR(20) NULL,
    shelf_label VARCHAR(160) NULL,
    comment_text TEXT NULL,
    expiry_raw VARCHAR(80) NULL,
    expiry_date DATE NULL,
    location_id BIGINT UNSIGNED NULL,
    department_id BIGINT UNSIGNED NULL,
    status ENUM('AVAILABLE', 'CHECKED_OUT', 'DISCARDED', 'MISSING') NOT NULL DEFAULT 'AVAILABLE',
    is_placeholder_id TINYINT(1) NOT NULL DEFAULT 0,
    discard_reason TEXT NULL,
    import_batch_id BIGINT UNSIGNED NULL,
    import_row_number INT UNSIGNED NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (bottle_id),
    KEY ix_bottles_compound_status (cims_id, status),
    KEY ix_bottles_location_status (location_id, status),
    KEY ix_bottles_department (department_id),
    KEY ix_bottles_status (status),
    KEY ix_bottles_expiry_date (expiry_date),
    KEY ix_bottles_import_row (import_batch_id, import_row_number),
    CONSTRAINT fk_bottles_compound
      FOREIGN KEY (cims_id) REFERENCES compound(cims_id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_bottles_location
      FOREIGN KEY (location_id) REFERENCES locations(id)
      ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT fk_bottles_department
      FOREIGN KEY (department_id) REFERENCES departments(id)
      ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT fk_bottles_import_batch
      FOREIGN KEY (import_batch_id) REFERENCES import_batches(id)
      ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT chk_bottles_quantity_nonnegative
      CHECK (quantity_value IS NULL OR quantity_value >= 0)
) ENGINE=InnoDB;

CREATE TABLE bottle_events (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    bottle_id VARCHAR(64) NOT NULL,
    event_type ENUM(
      'REGISTERED', 'CHECKED_OUT', 'CHECKED_IN', 'DISCARDED', 'RESTORED',
      'MOVED', 'QUANTITY_ADJUSTED', 'COMMENTED'
    ) NOT NULL,
    actor_user_code VARCHAR(32) NULL,
    from_location_id BIGINT UNSIGNED NULL,
    to_location_id BIGINT UNSIGNED NULL,
    previous_status VARCHAR(24) NULL,
    new_status VARCHAR(24) NULL,
    quantity_delta DECIMAL(16,6) NULL,
    note TEXT NULL,
    occurred_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY ix_bottle_events_bottle_time (bottle_id, occurred_at),
    KEY ix_bottle_events_actor_time (actor_user_code, occurred_at),
    CONSTRAINT fk_bottle_events_bottle
      FOREIGN KEY (bottle_id) REFERENCES bottles(bottle_id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_bottle_events_actor
      FOREIGN KEY (actor_user_code) REFERENCES users(user_code)
      ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT fk_bottle_events_from_location
      FOREIGN KEY (from_location_id) REFERENCES locations(id)
      ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT fk_bottle_events_to_location
      FOREIGN KEY (to_location_id) REFERENCES locations(id)
      ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE import_staging_rows (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    import_batch_id BIGINT UNSIGNED NOT NULL,
    source_row_number INT UNSIGNED NOT NULL,
    source_klara_id BIGINT UNSIGNED NULL,
    source_barcode VARCHAR(64) NULL,
    raw_row JSON NOT NULL,
    validation_status ENUM('PENDING', 'VALID', 'WARNING', 'ERROR', 'IMPORTED', 'SKIPPED') NOT NULL DEFAULT 'PENDING',
    validation_messages JSON NULL,
    cims_id BIGINT UNSIGNED NULL,
    bottle_id VARCHAR(64) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_import_staging_batch_row (import_batch_id, source_row_number),
    KEY ix_import_staging_barcode (source_barcode),
    KEY ix_import_staging_klara (source_klara_id),
    CONSTRAINT fk_import_staging_batch
      FOREIGN KEY (import_batch_id) REFERENCES import_batches(id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_import_staging_compound
      FOREIGN KEY (cims_id) REFERENCES compound(cims_id)
      ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT fk_import_staging_bottle
      FOREIGN KEY (bottle_id) REFERENCES bottles(bottle_id)
      ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB;

-- Notes for the importer (see plan section 4, Phase 2):
-- 1) Placeholder ids: the 86 'Inventering' rows without a 'Streckkod' get
--    bottle_id = 'TMP-#####' (sequential) and is_placeholder_id = 1. When a
--    real barcode label is later printed, UPDATE bottles SET bottle_id =
--    <real barcode>; all foreign keys follow via ON UPDATE CASCADE.
-- 2) Duplicate barcodes (7 pairs, all adjacent double-entries): import one
--    bottle per barcode, preferring the row with the complete data (in the
--    current export that is the first row of each pair, which also carries
--    Molekylvikt and Smiles), and mark the other staging row SKIPPED.
-- 3) 'Bäst före' contains only the value '0' (4,471 rows). Keep it in
--    expiry_raw and leave expiry_date NULL until the convention is confirmed.
-- 4) 'Byggnad' = the literal text 'Byggnad' is a header artifact (22 rows);
--    treat as NULL. 'Byggnad' and 'Våning' are otherwise nearly constant and
--    are preserved in import_staging_rows.raw_row only.
-- 5) 'Rum' person names are mapped to user codes by matching the display
--    names in CIMS_users.txt. Unmapped names -> bottle.location_id NULL plus
--    a warning row in the import report (2026-11-30: 'Klingegård, Fredrik',
--    25 rows, present in the users file without a code; 'Ranty, Emma',
--    1 row, absent from the users file).
-- 6) Typ='Max lagrad mängd' rows (50) never create bottles; they fill
--    compound.max_stored_quantity_value/unit.
-- 7) Rows without Typ (98, none with a quantity) create/update the compound
--    only.
-- 8) CAS values 'n.a.'/'N.A.'/'n/a'/'N/A' -> NULL plus warning; '90914-08-02'
--    -> warning (nonstandard format).
-- 9) The export columns Batch, Artikel, Kvalitet, Koncentration are 100%
--    empty and 'Beställare' holds 7 initial-like values; they are kept in
--    raw_row only. If future exports populate them, add bottles columns in a
--    migration.
-- 10) Bottles are durable inventory records: the application must never
--     DELETE bottle rows; use status='DISCARDED' plus a bottle_events row.