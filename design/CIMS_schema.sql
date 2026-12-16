-- CIMS schema for MySQL 8.0+
--
-- Primary migration source:
--   import/CBCS-YEARINVENTORY_2026-12-03-123400_2026.csv
--   23,054 rows, 48 semicolon-separated columns, profiled 2026-12-07.
-- The source is a Windows-1252, LF-delimited file and must be decoded
-- explicitly by the importer before values are stored as utf8mb4.
--
-- Supplemental chemistry source:
--   import/KLARA_2026-11-24_1023.xlsx
-- Join this workbook to the CSV by Klaraid/KLARA id for SMILES, molecular
-- weight and EG number. Do not independently load its inventory rows as a
-- second current inventory snapshot.
--
-- Core decisions:
--   * compound.cims_id carries the old Klaraid as the compound primary key.
--   * bottles.bottle_id carries the old Barcode. CSV barcodes are unique.
--   * Inventoryid identifies an annual product/room registration, not a
--     bottle; yearly copying creates new Inventoryid and transid values.
--   * Every bottle has one current sub_location. Storage locations and users
--     are both rows in sub_locations, under a parent row in locations.
--   * StorageBarcodeId is sub_locations.barcode. Storageid is the stable
--     scanner-label fallback when a storage barcode is missing.
--   * Egenskap is mapped through location_types and stored once on each
--     bottle. Physical sub-locations can accept multiple location types
--     through sub_location_location_types; USER destinations accept all.
--   * Imported barcoded bottles may retain NULL location_type until they
--     are classified. Moving such a bottle to a single-type physical
--     destination assigns that type; multi/untyped destinations require an
--     explicit classification.
--

CREATE DATABASE IF NOT EXISTS CIMS
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;
USE CIMS;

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
    source_org_id BIGINT UNSIGNED NULL,
    name VARCHAR(255) NOT NULL,
    business_area VARCHAR(255) NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_departments_source_org_id (source_org_id),
    UNIQUE KEY uq_departments_name (name)
) ENGINE=InnoDB;

CREATE TABLE suppliers (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    source_supplier_id BIGINT UNSIGNED NULL,
    name VARCHAR(255) NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_suppliers_source_supplier_id (source_supplier_id),
    KEY ix_suppliers_name (name)
) ENGINE=InnoDB;

-- One row per physical room or logical parent destination. Personal CSV
-- destinations are not rooms in CIMS: they become USER sub_locations under a
-- synthetic locations row named "Users CIMS".
CREATE TABLE locations (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    department_id BIGINT UNSIGNED NOT NULL,
    source_room_id BIGINT UNSIGNED NULL,
    source_room_barcode VARCHAR(64) NULL,
    name VARCHAR(255) NOT NULL,
    room_database VARCHAR(64) NULL,
    directory_path VARCHAR(255) NULL,
    property_name VARCHAR(255) NULL,
    building VARCHAR(255) NULL,
    floor VARCHAR(128) NULL,
    kind ENUM('ROOM', 'USER_HUB') NOT NULL DEFAULT 'ROOM',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_locations_source_room_id (source_room_id),
    UNIQUE KEY uq_locations_source_room_barcode (source_room_barcode),
    UNIQUE KEY uq_locations_department_name (department_id, name),
    KEY ix_locations_department_floor (department_id, floor),
    CONSTRAINT fk_locations_department
      FOREIGN KEY (department_id) REFERENCES departments(id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT chk_locations_user_hub
      CHECK (
        kind <> 'USER_HUB'
        OR (source_room_id IS NULL AND source_room_barcode IS NULL)
      )
) ENGINE=InnoDB;

-- Controlled bottle classifications. source_label_sv provides the direct
-- mapping from the current CSV's Egenskap value.
CREATE TABLE location_types (
    code VARCHAR(48) NOT NULL,
    display_name VARCHAR(80) NOT NULL,
    source_label_sv VARCHAR(128) NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    PRIMARY KEY (code),
    UNIQUE KEY uq_location_types_source_label_sv (source_label_sv)
) ENGINE=InnoDB;

INSERT INTO location_types (code, display_name, source_label_sv) VALUES
  ('ORGANIC_COMPOUNDS', 'Organic compounds', 'Organiska ämnen'),
  ('INORGANIC_SUBSTANCES_SALTS', 'Inorganic substances/Salts',
   'Oorganiska ämnen/Salter'),
  ('HYDRIDES', 'Hydrides', 'Hydrider'),
  ('FRIDGE', 'Fridge', 'Kyl'),
  ('FREEZER', 'Freezer', 'Frys -40'),
  ('ACIDS', 'Acids', 'Syror'),
  ('PRECURSORS', 'Precursors', 'Prekursorer'),
  ('CATALYSTS', 'Catalysts', 'Katalysatorer'),
  ('POISONS', 'Poisons', 'Gifter'),
  ('GASES', 'Gases', 'Gaser'),
  ('B_CLASS', 'B-class', 'A/B-kemikalier'),
  ('BASES', 'Bases', 'Baser');

-- A bottle always targets exactly one sub-location. Kinds are:
--   STORAGE: Storage/Storageid/StorageBarcodeId from the CSV.
--   ROOM:    synthetic direct-room target when Storage is blank; retains the
--            physical source room ID for deterministic annual re-imports.
--   USER:    user checkout target; barcode is the user code. A USER may retain
--            either the source room ID or source storage ID used to create it.
CREATE TABLE sub_locations (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    location_id BIGINT UNSIGNED NOT NULL,
    name VARCHAR(512) NOT NULL,
    kind ENUM('ROOM', 'STORAGE', 'USER') NOT NULL,
    source_storage_id BIGINT UNSIGNED NULL,
    source_room_id BIGINT UNSIGNED NULL,
    barcode VARCHAR(64) NULL,
    user_code VARCHAR(32) NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_sub_locations_source_storage_id (source_storage_id),
    UNIQUE KEY uq_sub_locations_source_room_id (source_room_id),
    UNIQUE KEY uq_sub_locations_barcode (barcode),
    UNIQUE KEY uq_sub_locations_user_code (user_code),
    KEY ix_sub_locations_location_kind (location_id, kind),
    CONSTRAINT fk_sub_locations_location
      FOREIGN KEY (location_id) REFERENCES locations(id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_sub_locations_user
      FOREIGN KEY (user_code) REFERENCES users(user_code)
      ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT chk_sub_locations_kind
      CHECK (
        (kind = 'USER' AND user_code IS NOT NULL
          AND NOT (source_storage_id IS NOT NULL
                   AND source_room_id IS NOT NULL))
        OR
        (kind = 'STORAGE' AND user_code IS NULL
          AND source_room_id IS NULL)
        OR
        (kind = 'ROOM' AND user_code IS NULL
          AND source_storage_id IS NULL
          AND source_room_id IS NOT NULL)
      ),
    CONSTRAINT chk_sub_locations_user_barcode
      CHECK (
        kind <> 'USER'
        OR (barcode IS NOT NULL AND barcode = user_code)
      )
) ENGINE=InnoDB;

-- Physical sub-locations may accept one or more bottle classifications.
-- USER sub-locations are unrestricted and must not have rows here.
CREATE TABLE sub_location_location_types (
    sub_location_id BIGINT UNSIGNED NOT NULL,
    location_type VARCHAR(48) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (sub_location_id, location_type),
    KEY ix_sub_location_location_types_type (location_type),
    CONSTRAINT fk_sub_location_location_types_sub_location
      FOREIGN KEY (sub_location_id) REFERENCES sub_locations(id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_sub_location_location_types_type
      FOREIGN KEY (location_type) REFERENCES location_types(code)
      ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

-- One row per KLARA catalogue product. cims_id is explicitly seeded with
-- Klaraid during import; new products continue AUTO_INCREMENT above the
-- imported maximum.
CREATE TABLE compound (
    cims_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name_prefix VARCHAR(256) NULL,
    name VARCHAR(512) NOT NULL,
    cas_number VARCHAR(64) NULL,
    ec_number VARCHAR(64) NULL,
    reach_number VARCHAR(128) NULL,
    index_number VARCHAR(64) NULL,
    internal_references TEXT NULL,
    molecular_formula VARCHAR(128) NULL,
    molecular_weight DECIMAL(18,6) NULL,
    monoisotopic_mass DECIMAL(18,9) NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (cims_id),
    KEY ix_compound_name (name(191)),
    KEY ix_compound_cas (cas_number),
    KEY ix_compound_ec (ec_number),
    KEY ix_compound_reach (reach_number)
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
    source_file_type ENUM('CSV', 'XLSX', 'OTHER') NOT NULL,
    file_sha256 CHAR(64) NOT NULL,
    character_set VARCHAR(48) NULL,
    delimiter_char VARCHAR(4) NULL,
    sheet_name VARCHAR(128) NULL,
    source_year SMALLINT UNSIGNED NULL,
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
    KEY ix_import_batches_source_year (source_year),
    CONSTRAINT fk_import_batches_uploaded_by
      FOREIGN KEY (uploaded_by_user_code) REFERENCES users(user_code)
      ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB;

-- Annual product-at-room registration. The CSV Inventoryid is not a
-- permanent physical-bottle key because yearly copying creates a new one.
CREATE TABLE inventory_registrations (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    source_year SMALLINT UNSIGNED NULL,
    source_inventory_id BIGINT UNSIGNED NULL,
    cims_id BIGINT UNSIGNED NOT NULL,
    department_id BIGINT UNSIGNED NOT NULL,
    home_sub_location_id BIGINT UNSIGNED NOT NULL,
    local_name VARCHAR(1024) NULL,
    comment_text TEXT NULL,
    max_stored_quantity_value DECIMAL(18,6) NULL,
    max_stored_quantity_unit VARCHAR(20) NULL,
    discarded_at DATE NULL,
    import_batch_id BIGINT UNSIGNED NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_inventory_registrations_source (
      source_year, source_inventory_id
    ),
    KEY ix_inventory_registrations_compound (cims_id),
    KEY ix_inventory_registrations_department_home (
      department_id, home_sub_location_id
    ),
    CONSTRAINT fk_inventory_registrations_compound
      FOREIGN KEY (cims_id) REFERENCES compound(cims_id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_inventory_registrations_department
      FOREIGN KEY (department_id) REFERENCES departments(id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_inventory_registrations_home
      FOREIGN KEY (home_sub_location_id) REFERENCES sub_locations(id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_inventory_registrations_import_batch
      FOREIGN KEY (import_batch_id) REFERENCES import_batches(id)
      ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT chk_inventory_registrations_source
      CHECK (
        (source_year IS NULL AND source_inventory_id IS NULL)
        OR
        (source_year IS NOT NULL AND source_inventory_id IS NOT NULL)
      ),
    CONSTRAINT chk_inventory_registrations_max_quantity
      CHECK (
        (max_stored_quantity_value IS NULL
          AND max_stored_quantity_unit IS NULL)
        OR
        (max_stored_quantity_value IS NOT NULL
          AND max_stored_quantity_value >= 0
          AND max_stored_quantity_unit IS NOT NULL)
      )
) ENGINE=InnoDB;

-- One row per physical bottle. Barcode is stable across yearly copying.
-- location_type comes from that bottle's Egenskap and is intentionally not a
-- compound property, so one cims_id may have bottles with different types.
-- It remains NULL for reviewed/imported bottles awaiting classification.
-- Source rows without a Barcode remain staged and are not inserted here.
CREATE TABLE bottles (
    bottle_id VARCHAR(64) NOT NULL,
    cims_id BIGINT UNSIGNED NOT NULL,
    inventory_registration_id BIGINT UNSIGNED NOT NULL,
    source_transaction_year SMALLINT UNSIGNED NULL,
    source_transaction_id BIGINT UNSIGNED NULL,
    source_record_type VARCHAR(80) NULL,
    sub_location_id BIGINT UNSIGNED NOT NULL,
    location_type VARCHAR(48) NULL,
    quantity_value DECIMAL(18,6) NULL,
    quantity_unit VARCHAR(20) NULL,
    normalized_quantity_value DECIMAL(24,9) NULL,
    normalized_quantity_unit VARCHAR(20) NULL,
    item_count INT UNSIGNED NULL,
    supplier_id BIGINT UNSIGNED NULL,
    purchaser_reference VARCHAR(255) NULL,
    article_number VARCHAR(255) NULL,
    concentration VARCHAR(255) NULL,
    package_size VARCHAR(128) NULL,
    package_unit VARCHAR(32) NULL,
    quality VARCHAR(255) NULL,
    batch_number VARCHAR(255) NULL,
    expiry_raw VARCHAR(80) NULL,
    expiry_date DATE NULL,
    free_text TEXT NULL,
    import_country VARCHAR(128) NULL,
    status ENUM('AVAILABLE', 'CHECKED_OUT', 'DISCARDED', 'MISSING') NOT NULL DEFAULT 'AVAILABLE',
    is_placeholder_id TINYINT(1) NOT NULL DEFAULT 0,
    discarded_at DATE NULL,
    discard_reason TEXT NULL,
    import_batch_id BIGINT UNSIGNED NULL,
    import_row_number INT UNSIGNED NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (bottle_id),
    UNIQUE KEY uq_bottles_source_transaction (
      source_transaction_year, source_transaction_id
    ),
    KEY ix_bottles_compound_status (cims_id, status),
    KEY ix_bottles_registration (inventory_registration_id),
    KEY ix_bottles_sub_location_status (sub_location_id, status),
    KEY ix_bottles_location_type (location_type),
    KEY ix_bottles_supplier (supplier_id),
    KEY ix_bottles_article_number (article_number),
    KEY ix_bottles_status (status),
    KEY ix_bottles_expiry_date (expiry_date),
    KEY ix_bottles_import_row (import_batch_id, import_row_number),
    CONSTRAINT fk_bottles_compound
      FOREIGN KEY (cims_id) REFERENCES compound(cims_id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_bottles_inventory_registration
      FOREIGN KEY (inventory_registration_id) REFERENCES inventory_registrations(id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_bottles_sub_location
      FOREIGN KEY (sub_location_id) REFERENCES sub_locations(id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_bottles_location_type
      FOREIGN KEY (location_type) REFERENCES location_types(code)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_bottles_supplier
      FOREIGN KEY (supplier_id) REFERENCES suppliers(id)
      ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT fk_bottles_import_batch
      FOREIGN KEY (import_batch_id) REFERENCES import_batches(id)
      ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT chk_bottles_source_transaction
      CHECK (
        (source_transaction_year IS NULL
          AND source_transaction_id IS NULL)
        OR
        (source_transaction_year IS NOT NULL
          AND source_transaction_id IS NOT NULL)
      ),
    CONSTRAINT chk_bottles_quantity_nonnegative
      CHECK (quantity_value IS NULL OR quantity_value >= 0),
    CONSTRAINT chk_bottles_normalized_quantity_nonnegative
      CHECK (
        normalized_quantity_value IS NULL
        OR normalized_quantity_value >= 0
      ),
    CONSTRAINT chk_bottles_item_count_nonnegative
      CHECK (item_count IS NULL OR item_count >= 0),
    CONSTRAINT chk_bottles_discarded_date
      CHECK (status <> 'DISCARDED' OR discarded_at IS NOT NULL)
) ENGINE=InnoDB;

CREATE TABLE bottle_events (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    bottle_id VARCHAR(64) NOT NULL,
    event_type ENUM(
      'IMPORTED', 'REGISTERED', 'CHECKED_OUT', 'CHECKED_IN', 'DISCARDED',
      'RESTORED', 'MOVED', 'QUANTITY_ADJUSTED', 'COMMENTED',
      'BARCODE_REPLACED', 'LOCATION_TYPE_CHANGED'
    ) NOT NULL,
    actor_user_code VARCHAR(32) NULL,
    from_sub_location_id BIGINT UNSIGNED NULL,
    to_sub_location_id BIGINT UNSIGNED NULL,
    previous_status ENUM('AVAILABLE', 'CHECKED_OUT', 'DISCARDED', 'MISSING') NULL,
    new_status ENUM('AVAILABLE', 'CHECKED_OUT', 'DISCARDED', 'MISSING') NULL,
    previous_location_type VARCHAR(48) NULL,
    new_location_type VARCHAR(48) NULL,
    quantity_delta DECIMAL(18,6) NULL,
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
    CONSTRAINT fk_bottle_events_from_sub_location
      FOREIGN KEY (from_sub_location_id) REFERENCES sub_locations(id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_bottle_events_to_sub_location
      FOREIGN KEY (to_sub_location_id) REFERENCES sub_locations(id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_bottle_events_previous_location_type
      FOREIGN KEY (previous_location_type) REFERENCES location_types(code)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_bottle_events_new_location_type
      FOREIGN KEY (new_location_type) REFERENCES location_types(code)
      ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE import_staging_rows (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    import_batch_id BIGINT UNSIGNED NOT NULL,
    source_row_number INT UNSIGNED NOT NULL,
    source_year SMALLINT UNSIGNED NULL,
    source_inventory_id BIGINT UNSIGNED NULL,
    source_transaction_id BIGINT UNSIGNED NULL,
    source_klara_id BIGINT UNSIGNED NULL,
    source_barcode VARCHAR(64) NULL,
    source_storage_barcode VARCHAR(64) NULL,
    source_record_type VARCHAR(80) NULL,
    record_kind ENUM(
      'BOTTLE', 'MAX_STORED', 'ROOM_PLACEMENT',
      'STORAGE_PLACEMENT', 'COMPOUND_ONLY', 'UNKNOWN'
    ) NOT NULL DEFAULT 'UNKNOWN',
    raw_row JSON NOT NULL,
    validation_status ENUM(
      'PENDING', 'VALID', 'WARNING', 'ERROR', 'IMPORTED', 'SKIPPED'
    ) NOT NULL DEFAULT 'PENDING',
    validation_messages JSON NULL,
    cims_id BIGINT UNSIGNED NULL,
    inventory_registration_id BIGINT UNSIGNED NULL,
    bottle_id VARCHAR(64) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_import_staging_batch_row (
      import_batch_id, source_row_number
    ),
    KEY ix_import_staging_transaction (source_transaction_id),
    KEY ix_import_staging_barcode (source_barcode),
    KEY ix_import_staging_storage_barcode (source_storage_barcode),
    KEY ix_import_staging_klara (source_klara_id),
    CONSTRAINT fk_import_staging_batch
      FOREIGN KEY (import_batch_id) REFERENCES import_batches(id)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_import_staging_compound
      FOREIGN KEY (cims_id) REFERENCES compound(cims_id)
      ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT fk_import_staging_registration
      FOREIGN KEY (inventory_registration_id)
      REFERENCES inventory_registrations(id)
      ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT fk_import_staging_bottle
      FOREIGN KEY (bottle_id) REFERENCES bottles(bottle_id)
      ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB;

DELIMITER $$

CREATE DEFINER = 'cims_user'@'localhost'
TRIGGER trg_bottles_placement_before_insert
BEFORE INSERT ON bottles
FOR EACH ROW
BEGIN
    DECLARE destination_kind VARCHAR(16);

    SELECT kind
      INTO destination_kind
      FROM sub_locations
     WHERE id = NEW.sub_location_id;

    IF destination_kind IS NOT NULL
       AND destination_kind <> 'USER'
       AND NEW.location_type IS NULL
       AND (
         NEW.import_batch_id IS NULL
         OR NEW.import_row_number IS NULL
       ) THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'A physical placement requires a bottle location_type outside import';
    ELSEIF destination_kind IS NOT NULL
       AND destination_kind <> 'USER'
       AND NEW.location_type IS NOT NULL
       AND NOT EXISTS (
         SELECT 1
           FROM sub_location_location_types
          WHERE sub_location_id = NEW.sub_location_id
            AND location_type = NEW.location_type
       ) THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'Physical sub-location must accept the bottle location_type';
    END IF;
END$$

CREATE DEFINER = 'cims_user'@'localhost'
TRIGGER trg_bottles_placement_before_update
BEFORE UPDATE ON bottles
FOR EACH ROW
BEGIN
    DECLARE destination_kind VARCHAR(16);
    DECLARE accepted_type_count INT;
    DECLARE sole_accepted_type VARCHAR(48);

    SELECT kind
      INTO destination_kind
      FROM sub_locations
     WHERE id = NEW.sub_location_id;

    IF destination_kind IS NOT NULL
       AND destination_kind <> 'USER'
       AND NEW.sub_location_id <> OLD.sub_location_id
       AND NEW.location_type IS NULL
       AND NOT (
         COALESCE(@cims_source_location_sync, 0) = 1
         AND NEW.import_batch_id IS NOT NULL
         AND NEW.import_row_number IS NOT NULL
       ) THEN
        SELECT COUNT(*), MAX(location_type)
          INTO accepted_type_count, sole_accepted_type
          FROM sub_location_location_types
         WHERE sub_location_id = NEW.sub_location_id;

        IF accepted_type_count = 1 THEN
            SET NEW.location_type = sole_accepted_type;
        ELSE
            SIGNAL SQLSTATE '45000'
              SET MESSAGE_TEXT = 'An unclassified bottle requires a single-type physical destination or explicit classification';
        END IF;
    END IF;

    IF destination_kind IS NOT NULL
       AND destination_kind <> 'USER'
       AND NEW.location_type IS NULL
       AND (
         NEW.sub_location_id <> OLD.sub_location_id
         OR OLD.location_type IS NOT NULL
       )
       AND NOT (
         COALESCE(@cims_source_location_sync, 0) = 1
         AND NEW.import_batch_id IS NOT NULL
         AND NEW.import_row_number IS NOT NULL
       ) THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'A classified bottle cannot become unclassified at a physical placement';
    ELSEIF destination_kind IS NOT NULL
       AND destination_kind <> 'USER'
       AND NEW.location_type IS NOT NULL
       AND NOT EXISTS (
         SELECT 1
           FROM sub_location_location_types
          WHERE sub_location_id = NEW.sub_location_id
            AND location_type = NEW.location_type
       ) THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'Physical sub-location must accept the bottle location_type';
    END IF;
END$$

CREATE DEFINER = 'cims_user'@'localhost'
TRIGGER trg_sub_location_types_before_insert
BEFORE INSERT ON sub_location_location_types
FOR EACH ROW
BEGIN
    DECLARE destination_kind VARCHAR(16);

    SELECT kind
      INTO destination_kind
      FROM sub_locations
     WHERE id = NEW.sub_location_id;

    IF destination_kind = 'USER' THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'USER sub-locations must not have restricted location types';
    END IF;
END$$

CREATE DEFINER = 'cims_user'@'localhost'
TRIGGER trg_sub_location_types_before_update
BEFORE UPDATE ON sub_location_location_types
FOR EACH ROW
BEGIN
    DECLARE destination_kind VARCHAR(16);

    SELECT kind
      INTO destination_kind
      FROM sub_locations
     WHERE id = NEW.sub_location_id;

    IF destination_kind = 'USER' THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'USER sub-locations must not have restricted location types';
    ELSEIF EXISTS (
      SELECT 1
        FROM bottles
       WHERE sub_location_id = OLD.sub_location_id
         AND location_type = OLD.location_type
    ) THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'Cannot replace a location_type used by a bottle at this destination';
    END IF;
END$$

CREATE DEFINER = 'cims_user'@'localhost'
TRIGGER trg_sub_location_types_before_delete
BEFORE DELETE ON sub_location_location_types
FOR EACH ROW
BEGIN
    IF EXISTS (
      SELECT 1
        FROM bottles
       WHERE sub_location_id = OLD.sub_location_id
         AND location_type = OLD.location_type
    ) THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'Cannot remove a location_type used by a bottle at this destination';
    END IF;
END$$

CREATE DEFINER = 'cims_user'@'localhost'
TRIGGER trg_sub_locations_placement_before_update
BEFORE UPDATE ON sub_locations
FOR EACH ROW
BEGIN
    IF NEW.kind = 'USER'
       AND EXISTS (
         SELECT 1
           FROM sub_location_location_types
          WHERE sub_location_id = NEW.id
       ) THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'USER sub-locations must not have restricted location types';
    ELSEIF NEW.kind <> 'USER'
       AND EXISTS (
         SELECT 1
           FROM bottles b
          WHERE b.sub_location_id = NEW.id
            AND b.location_type IS NOT NULL
            AND NOT EXISTS (
              SELECT 1
                FROM sub_location_location_types slt
               WHERE slt.sub_location_id = NEW.id
                 AND slt.location_type = b.location_type
            )
       ) THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'Physical sub-location must accept every current bottle location_type';
    END IF;
END$$

DELIMITER ;

-- Import rules that must be implemented in code (not inferred from DDL):
-- 1) Read the CSV as Windows-1252 with delimiter ';', LF line endings and
--    exactly the 48 expected headers. Store decoded Unicode in raw_row JSON.
-- 2) Bottle rows are 19,837 Inventering plus 3,040 Inköp rows. The 86
--    Inventering rows without Barcode remain in import_staging_rows until a
--    barcode is supplied. TMP-{transid} is retained only as a candidate
--    staging identifier. A row without both Barcode and transid is an error.
-- 3) Barcode is the durable match key for re-imports. Inventoryid and transid
--    change on yearly copy and must not be used as physical-bottle identity.
-- 4) Max lagrad mängd updates inventory_registrations, not compound. The 98
--    rumsplacering and 29 Skåpslacering rows seed registration/location
--    metadata but never create bottles.
-- 5) A source physical room becomes a locations row plus one ROOM
--    sub-location for direct-room bottles. A Storage row becomes a STORAGE
--    sub-location keyed by Storageid. StorageBarcodeId is its barcode and
--    may be NULL (8 source storage IDs on 37 rows have no barcode).
-- 6) Personal room destinations become USER sub-locations beneath the
--    logical "Users CIMS" location. A Storage row whose StorageBarcodeId is
--    a confirmed user code (nine Temporary users|... paths on 73 rows) is
--    also one USER sub-location; retain its Storageid and do not create a
--    duplicate STORAGE row. Report display-name aliases/new users. Do not
--    classify all r... barcodes as users; On top of locker chem store is a
--    room and ordinary r... storage barcodes can exist.
-- 7) Kasserad belongs to inventory_registrations.discarded_at and marks
--    each linked materialized bottle DISCARDED. Discarded sets the bottle
--    transaction status/date directly; if both exist, Discarded wins for
--    bottles.discarded_at. Do not delete either record.
-- 8) The leading apostrophe in CSV cas values is format protection. Strip
--    it for compound.cas_number but retain the raw source value in JSON.
-- 9) bastfore='0' means no expiry date: keep raw '0' and store NULL expiry_date.
-- 10) Map each populated bottle Egenskap exactly through
--     location_types.source_label_sv. A physical destination may accept
--     multiple bottle types; never replace a populated bottle value.
--     The 730 blank bottle rows are reconciled by destination: 308 inherit
--     the one unambiguous physical type and 422 remain unresolved. Of those,
--     382 barcoded bottles are materialized with NULL location_type and 40
--     barcode-less rows remain staged.
-- 11) Preserve Beställare, artnr, conc, pack_size, pack_unit and quality in
--     their bottle columns even where they are blank in this snapshot.
-- 12) Use the XLSX only to supplement matching Klaraid values with SMILES,
--     molecular weight and EG number. Do not recreate XLSX-only bottles.
