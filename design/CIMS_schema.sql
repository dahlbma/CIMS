-- CIMS starter schema for MySQL 8.0+
-- One reagent/catalogue record can have many physical bottles.
-- Review the import assumptions in CIMS_implementation_plan_sample_refined.md
-- before loading the full 23,000-row KLARA export.

CREATE DATABASE IF NOT EXISTS CIMS
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;
USE CIMS;

CREATE TABLE users (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    external_user_code VARCHAR(32) NULL,
    display_name VARCHAR(160) NOT NULL,
    email VARCHAR(255) NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_users_external_code (external_user_code),
    KEY ix_users_display_name (display_name)
) ENGINE=InnoDB;

CREATE TABLE departments (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name VARCHAR(255) NOT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_departments_name (name)
) ENGINE=InnoDB;

CREATE TABLE storage_locations (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    building VARCHAR(128) NOT NULL DEFAULT '',
    floor VARCHAR(128) NOT NULL DEFAULT '',
    room VARCHAR(128) NOT NULL DEFAULT '',
    storage_label VARCHAR(128) NOT NULL DEFAULT '',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_storage_location (building, floor, room, storage_label)
) ENGINE=InnoDB;

CREATE TABLE reagents (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    klara_id BIGINT UNSIGNED NULL,
    name VARCHAR(512) NOT NULL,
    cas_number VARCHAR(32) NULL,
    ec_number VARCHAR(32) NULL,
    molecular_weight DECIMAL(16,6) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_reagents_klara_id (klara_id),
    KEY ix_reagents_name (name(191)),
    KEY ix_reagents_cas (cas_number),
    KEY ix_reagents_ec (ec_number)
) ENGINE=InnoDB;

CREATE TABLE reagent_structures (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    reagent_id BIGINT UNSIGNED NOT NULL,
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
    PRIMARY KEY (id),
    UNIQUE KEY uq_reagent_structures_reagent (reagent_id),
    KEY ix_reagent_structures_inchikey (inchikey),
    CONSTRAINT fk_reagent_structures_reagent
      FOREIGN KEY (reagent_id) REFERENCES reagents(id)
      ON UPDATE RESTRICT ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE import_batches (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    source_file_name VARCHAR(255) NOT NULL,
    file_sha256 CHAR(64) NOT NULL,
    sheet_name VARCHAR(128) NULL,
    status ENUM('UPLOADED', 'VALIDATING', 'VALIDATED', 'IMPORTED', 'PARTIAL', 'FAILED') NOT NULL DEFAULT 'UPLOADED',
    uploaded_by_user_id BIGINT UNSIGNED NULL,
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
      FOREIGN KEY (uploaded_by_user_id) REFERENCES users(id)
      ON UPDATE RESTRICT ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE bottles (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    reagent_id BIGINT UNSIGNED NOT NULL,
    barcode VARCHAR(64) NULL,
    source_record_type VARCHAR(80) NULL,
    quantity_value DECIMAL(16,6) NULL,
    quantity_unit VARCHAR(20) NULL,
    batch_number VARCHAR(160) NULL,
    article_number VARCHAR(160) NULL,
    quality VARCHAR(120) NULL,
    concentration VARCHAR(120) NULL,
    expiry_date DATE NULL,
    expiry_raw VARCHAR(80) NULL,
    comment_text TEXT NULL,
    requester_raw VARCHAR(255) NULL,
    requester_user_id BIGINT UNSIGNED NULL,
    location_id BIGINT UNSIGNED NULL,
    department_id BIGINT UNSIGNED NULL,
    status ENUM('AVAILABLE', 'CHECKED_OUT', 'DISCARDED', 'MISSING') NOT NULL DEFAULT 'AVAILABLE',
    checked_out_to_user_id BIGINT UNSIGNED NULL,
    checked_out_by_user_id BIGINT UNSIGNED NULL,
    checked_out_at DATETIME NULL,
    discarded_by_user_id BIGINT UNSIGNED NULL,
    discarded_at DATETIME NULL,
    discard_reason TEXT NULL,
    import_batch_id BIGINT UNSIGNED NULL,
    import_row_number INT UNSIGNED NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_bottles_barcode (barcode),
    KEY ix_bottles_reagent_status (reagent_id, status),
    KEY ix_bottles_location_status (location_id, status),
    KEY ix_bottles_department (department_id),
    KEY ix_bottles_checked_out_to (checked_out_to_user_id),
    KEY ix_bottles_expiry_date (expiry_date),
    KEY ix_bottles_import_row (import_batch_id, import_row_number),
    CONSTRAINT fk_bottles_reagent
      FOREIGN KEY (reagent_id) REFERENCES reagents(id)
      ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_bottles_requester
      FOREIGN KEY (requester_user_id) REFERENCES users(id)
      ON UPDATE RESTRICT ON DELETE SET NULL,
    CONSTRAINT fk_bottles_location
      FOREIGN KEY (location_id) REFERENCES storage_locations(id)
      ON UPDATE RESTRICT ON DELETE SET NULL,
    CONSTRAINT fk_bottles_department
      FOREIGN KEY (department_id) REFERENCES departments(id)
      ON UPDATE RESTRICT ON DELETE SET NULL,
    CONSTRAINT fk_bottles_checked_out_to
      FOREIGN KEY (checked_out_to_user_id) REFERENCES users(id)
      ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_bottles_checked_out_by
      FOREIGN KEY (checked_out_by_user_id) REFERENCES users(id)
      ON UPDATE RESTRICT ON DELETE SET NULL,
    CONSTRAINT fk_bottles_discarded_by
      FOREIGN KEY (discarded_by_user_id) REFERENCES users(id)
      ON UPDATE RESTRICT ON DELETE SET NULL,
    CONSTRAINT fk_bottles_import_batch
      FOREIGN KEY (import_batch_id) REFERENCES import_batches(id)
      ON UPDATE RESTRICT ON DELETE SET NULL,
    CONSTRAINT chk_bottles_quantity_nonnegative
      CHECK (quantity_value IS NULL OR quantity_value >= 0),
    CONSTRAINT chk_bottles_checkout_fields
      CHECK (
        (status = 'CHECKED_OUT' AND checked_out_to_user_id IS NOT NULL AND checked_out_at IS NOT NULL)
        OR
        (status <> 'CHECKED_OUT' AND checked_out_to_user_id IS NULL AND checked_out_at IS NULL)
      )
) ENGINE=InnoDB;

CREATE TABLE bottle_events (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    bottle_id BIGINT UNSIGNED NOT NULL,
    event_type ENUM(
      'REGISTERED', 'CHECKED_OUT', 'CHECKED_IN', 'DISCARDED', 'RESTORED',
      'MOVED', 'QUANTITY_ADJUSTED', 'COMMENTED'
    ) NOT NULL,
    actor_user_id BIGINT UNSIGNED NULL,
    recipient_user_id BIGINT UNSIGNED NULL,
    from_location_id BIGINT UNSIGNED NULL,
    to_location_id BIGINT UNSIGNED NULL,
    previous_status VARCHAR(24) NULL,
    new_status VARCHAR(24) NULL,
    quantity_delta DECIMAL(16,6) NULL,
    note TEXT NULL,
    occurred_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY ix_bottle_events_bottle_time (bottle_id, occurred_at),
    KEY ix_bottle_events_actor_time (actor_user_id, occurred_at),
    CONSTRAINT fk_bottle_events_bottle
      FOREIGN KEY (bottle_id) REFERENCES bottles(id)
      ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_bottle_events_actor
      FOREIGN KEY (actor_user_id) REFERENCES users(id)
      ON UPDATE RESTRICT ON DELETE SET NULL,
    CONSTRAINT fk_bottle_events_recipient
      FOREIGN KEY (recipient_user_id) REFERENCES users(id)
      ON UPDATE RESTRICT ON DELETE SET NULL,
    CONSTRAINT fk_bottle_events_from_location
      FOREIGN KEY (from_location_id) REFERENCES storage_locations(id)
      ON UPDATE RESTRICT ON DELETE SET NULL,
    CONSTRAINT fk_bottle_events_to_location
      FOREIGN KEY (to_location_id) REFERENCES storage_locations(id)
      ON UPDATE RESTRICT ON DELETE SET NULL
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
    reagent_id BIGINT UNSIGNED NULL,
    bottle_id BIGINT UNSIGNED NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_import_staging_batch_row (import_batch_id, source_row_number),
    KEY ix_import_staging_barcode (source_barcode),
    KEY ix_import_staging_klara (source_klara_id),
    CONSTRAINT fk_import_staging_batch
      FOREIGN KEY (import_batch_id) REFERENCES import_batches(id)
      ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_import_staging_reagent
      FOREIGN KEY (reagent_id) REFERENCES reagents(id)
      ON UPDATE RESTRICT ON DELETE SET NULL,
    CONSTRAINT fk_import_staging_bottle
      FOREIGN KEY (bottle_id) REFERENCES bottles(id)
      ON UPDATE RESTRICT ON DELETE SET NULL
) ENGINE=InnoDB;

-- Notes for implementation:
-- 1) Convert blank barcode cells to NULL before insert. Empty strings would collide
--    under uq_bottles_barcode; multiple NULL values are allowed by MySQL.
-- 2) Keep the literal KLARA expiry field in bottles.expiry_raw. Populate expiry_date
--    only after the meaning of values such as "0" is confirmed.
-- 3) Treat bottles as durable inventory records. The application should not DELETE
--    bottle rows; use status='DISCARDED' and append a bottle_events record.
-- 4) The importer should stage and validate the entire workbook before committing.
