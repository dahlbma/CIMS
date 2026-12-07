# CIMS - implementation plan and data model

Backend: Python + FastAPI, SQLAlchemy/Alembic and a local MySQL 8.0+ database named `CIMS`. Frontend: React + TypeScript. The companion file `CIMS_schema.sql` contains the initial DDL.

## 1. Source files and verified import facts

### 1.1 Primary inventory source: the 2026 CSV

`import/CBCS-YEARINVENTORY_2026-12-03-123400_2026.csv` is the primary migration source. It is a 48-column, semicolon-separated Windows-1252 export with LF line endings. The importer must decode it explicitly, then write Unicode JSON/database values; it must not pass the bytes through as UTF-8.

The accompanying `import/explanation_Registreringsuppgifter.pdf` describes the original columns A-AO (41 columns). The replacement file adds `Beställare`, `artnr`, `conc`, `pack_size`, `pack_unit`, `quality` and `Egenskap`, which are part of the importer contract even though the PDF does not yet document them. The file contains **23,054 data rows** for year 2026:

- **Compounds:** 14,462 distinct `Klaraid` values. `Klaraid` remains the carried-over CIMS compound identifier.
- **Registrations:** 16,151 distinct `Inventoryid` values. An inventory registration is the annual registration of one KLARA product at one organization and room; it can own several transactions.
- **Physical-bottle rows:** 22,877 rows have `transtyp='Inventering'` (19,837) or `transtyp='Inköp'` (3,040). Of these, 22,791 have a unique `Barcode`; the remaining 86 `Inventering` rows have no barcode and become placeholder bottles.
- **Non-bottle rows:** 50 `Max lagrad mängd`, 98 `rumsplacering`, and 29 `Skåpslacering` rows. These update registration/location metadata or are retained as placement-only staging records; they do not create bottles.
- **Transaction identity:** 22,956 rows have a unique `transid`; only the 98 `rumsplacering` rows lack one. `Inventoryid` and `transid` are recreated during a yearly copy, so they are source metadata, not permanent physical-bottle identities. `Barcode` survives yearly copying and is the stable bottle key.
- **Current-location hierarchy:** 36 `Roomid` values are consistent with their `Room` labels. There are 1,701 distinct `Storageid` values; 1,693 have a `StorageBarcodeId`. Eight storage IDs, on 37 rows, have no storage barcode and remain addressable by stable KLARA `Storageid`.
- **Bottle classification:** 22,147 bottle rows have one of 12 `Egenskap` values; 730 bottle rows have a blank value. The two populated `Egenskap` values on `Max lagrad mängd` rows are retained in staging but do not create bottles.
- **Discard status:** 247 rows have a transaction `Discarded` date; 159 rows carry the product-level `kasserad` date. The importer must preserve these as discarded history rather than dropping them.
- **Users:** 707 rows have `floor='Users CIMS'`. They comprise 672 personal-destination rows across 16 named locations and the 35-row physical room `On top of locker chem store`. Nine `Temporary users|...` storage paths, covering 73 rows under A5300, carry confirmed user codes in `StorageBarcodeId`.
- `Storage` is a full, pipe-delimited path (`L04|64c`, `Chemistry fridge 1|Box F2`, and so on). It is kept as one terminal sub-location path in CIMS; splitting every level is not required for the first release.

The CSV supplies operational data that must be stored: `Inventoryid`, `transid`, amount and normalized amount/unit, supplier, purchaser reference, article/concentration/package/quality values, batch, expiry/free text, import country, placement records, `Egenskap`, and discarded dates. It does not contain SMILES, molecular weight, or the old EG number.

### 1.2 Supplemental chemistry source: the older workbook

`import/KLARA_2026-11-24_1023.xlsx` contains the older 22-column view with **22,765 rows** and 14,384 distinct KLARA IDs. It remains useful for chemistry-only fields (`Smiles`, molecular weight, and `EG-nummer`) that are absent from the CSV. It must not be loaded independently as a second current-inventory snapshot.

The two files are snapshots rather than byte-identical copies:

- The CSV has 14,462 KLARA IDs and the workbook has 14,384: 14,381 overlap, 81 are CSV-only, and 3 are workbook-only.
- The CSV has 22,791 distinct bottle barcodes. The workbook has 22,531 populated barcode values representing 22,524 distinct barcodes because seven barcodes are duplicated. The sets contain 22,518 shared barcodes, 273 CSV-only barcodes, and 6 workbook-only barcodes.
- The workbook's seven duplicated barcodes are not duplicated in the CSV. The CSV barcode set is unique.

Use the CSV as the authoritative current migration inventory. Join the workbook chemistry supplement by `Klaraid`/`KLARA id`; create current inventory only from CSV bottle rows. An unmatched workbook-only compound may be retained as a source staging record for review, but must not silently recreate a missing bottle.

### 1.3 User file

`import/CIMS_users.txt` supplies 24 well-formed semicolon-separated `user_code;display_name` pairs. The CSV is more authoritative for personal-location codes in this snapshot:

- `Klingegård, Fredrik` has `RoomBarcodeId='r1706'`, but is absent from the user file.
- `Ranty, Emma` has `RoomBarcodeId='r7135'`, but is absent from the user file.
- The CSV's `Scobie, Martin` corresponds to `r1719 Scobie` in the user file.

The importer creates user-sub-location candidates from the 16 personal `Room` destinations and from the nine `Temporary users|...` storage records whose `StorageBarcodeId` is a confirmed user code. It reports aliases/new users for confirmation rather than silently treating every `r...` barcode as a person. `On top of locker chem store` remains a room even though its floor is `Users CIMS`; its `r1700` barcode is a room barcode. Temporary-user storage records are merged into `USER` sub-locations rather than duplicated as both storage and user records.

## 2. Core modelling decisions

### 2.1 Compound

`compound` is the catalogue-level chemical record. Its own primary key, `cims_id`, is the old `Klaraid`/`KLARA id` value. New compounds continue the MySQL `AUTO_INCREMENT` sequence above the largest imported ID.

Compound identity never uses name or CAS alone. `Klaraid` is the merge key; conflicting prefix/name/CAS/structure data for one ID is retained in staging and reported.

The CSV maps `prefix` and `prodnam` separately so the original sort/name components are not lost. `Egetnamn` is registration-local and belongs to `inventory_registrations.local_name`, not to the compound catalogue name.

### 2.2 Annual inventory registration

`inventory_registrations` represents `Inventoryid`: one product registered for a year at an organization and home room. It stores:

- the source year and `Inventoryid`;
- the compound and department;
- the home/root room destination;
- local display name and product-level `Kommentar`;
- the `Max lagrad mängd` limit;
- the product-level `kasserad` date.

`source_year + source_inventory_id` is unique. Because yearly copying generates new inventory IDs, these values are not used as bottle identity.

### 2.3 Bottle

`bottles` represents a physical container. For a barcoded CSV row, `bottle_id = Barcode`. Every one of the 86 label-less `Inventering` rows receives a deterministic placeholder such as `TMP-2843384` derived from `transid` and is marked `is_placeholder_id=1`. When a real label is assigned, update the primary key; all foreign keys use `ON UPDATE CASCADE`.

Imported bottle rows retain:

- source transaction type and current-year `transid`;
- quantity and original unit;
- normalized quantity/category;
- supplier, purchaser reference, article number, concentration, package size/unit,
  quality, batch, item count, expiry, free text, and import country;
- the annual inventory registration;
- its current sub-location;
- its `location_type` mapped from `Egenskap`;
- current status and discard date.

### 2.4 Locations, sub-locations and users

`locations` and `sub_locations` are separate:

1. `locations` is the physical room or logical parent destination. Physical source rooms store `Room`, `Roomid`, `RoomBarcodeId`, `RoomDB`, and the site/building/floor hierarchy. Personal-room source IDs are retained on their `USER` sub-location instead.
2. `sub_locations` is a scannable destination inside a location. It covers:
   - a `STORAGE` record from `Storage`, `Storageid`, and `StorageBarcodeId`;
   - a synthetic `ROOM` record keyed by the source `Roomid` for a bottle placed directly in a room without a storage path;
   - a `USER` record linked one-to-one to `users.user_code`, sourced either from a personal room barcode or a confirmed user-code `StorageBarcodeId`.

Every bottle references one current `sub_location_id`; the parent `locations` row is reached through that FK. This gives room moves, storage moves and checkout to a user the same core operation: change `sub_location_id`.

Personal CSV room destinations are materialized as `USER` sub-locations under the logical `Users CIMS` location. `Temporary users|...` storage destinations are materialized as `USER` sub-locations under their real physical room, with both `source_storage_id` and the user-code barcode retained. Other physical `Storage` destinations are `STORAGE` sub-locations. A missing storage barcode is allowed; `source_storage_id` remains the stable import key.

### 2.5 `location_type`

`bottles.location_type` records the storage restriction/category of the bottle. Initial controlled values are:

| CSV `Egenskap` | CIMS code | English display name |
|---|---|---|
| `Organiska ämnen` | `ORGANIC_COMPOUNDS` | Organic compounds |
| `Oorganiska ämnen/Salter` | `INORGANIC_SUBSTANCES_SALTS` | Inorganic substances/Salts |
| `Hydrider` | `HYDRIDES` | Hydrides |
| `Kyl` | `FRIDGE` | Fridge |
| `Frys -40` | `FREEZER` | Freezer |
| `Syror` | `ACIDS` | Acids |
| `Prekursorer` | `PRECURSORS` | Precursors |
| `Katalysatorer` | `CATALYSTS` | Catalysts |
| `Gifter` | `POISONS` | Poisons |
| `Gaser` | `GASES` | Gases |
| `A/B-kemikalier` | `B_CLASS` | B-class |
| `Baser` | `BASES` | Bases |

`location_types` is a lookup table, so future values can be added by data migration rather than changing an enum. Each row stores its exact Swedish `source_label_sv`, stable CIMS code and English `display_name`. Importers match `Egenskap` exactly through that lookup; they do not infer a category from `Room`, `Storage`, or a compound name.

In the current file, 22,147 bottle rows map to one of the 12 values. The 730 bottle rows with blank `Egenskap` remain NULL and are warning-visible until a reviewed category is entered. Unknown values in a future file are retained in staging and reported rather than silently mapped.

`location_type` is a bottle property, not a replacement for its current room/sub-location and not the same field as `sub_locations.kind`.

### 2.6 Status and audit

`bottles.status` is the current operational state: `AVAILABLE`, `CHECKED_OUT`, `DISCARDED`, or `MISSING`.

- A bottle at a `USER` sub-location is `CHECKED_OUT`; storage or room sub-locations produce `AVAILABLE`.
- Checkout is a move to a user sub-location. Check-in is a move to a room/storage sub-location.
- `Discarded` is imported as `DISCARDED` with its source date. A normal UI discard action requires a reason and never deletes the bottle.
- `Kasserad` is applied at `inventory_registrations` level as the whole registration's closure date. If it also implies all linked bottles are discarded, the importer creates corresponding bottle/audit state during a reviewed migration step.
- `DISCARDED` and `MISSING` bottles keep their last sub-location.
- Registration, moves, checkout, check-in, discard, restore, barcode replacement, classification, comment and quantity changes append `bottle_events` in the same transaction. Classification events retain the previous and new lookup code.
- The normal application never physically deletes compounds, bottles, users, locations, sub-locations or events; inactive records remain auditable.

## 3. Proposed MySQL tables

| Table | Purpose |
|---|---|
| `compound` | One KLARA product/catalogue row keyed by carried-over `cims_id`. |
| `compound_structures` | Original and canonical structure representations and RDKit parse state. |
| `departments` | Source `Organisation`, `Orgid`, and `Verksamhet` hierarchy. |
| `users` | CIMS user identity keyed by the `r...` code. |
| `suppliers` | Normalized source supplier IDs and names. |
| `locations` | Room/parent destination plus source site/building/floor metadata. |
| `sub_locations` | Unified storage, room-default, and user destinations. |
| `location_types` | Swedish source labels, stable codes and English display names for bottle classification. |
| `inventory_registrations` | Annual `Inventoryid` registration and max-storage policy. |
| `bottles` | One physical container; barcode, current sub-location, classification, status, quantity and operational metadata. |
| `bottle_events` | Append-only lifecycle audit. |
| `import_batches` | File hash, source format, row counts, status, and summary. |
| `import_staging_rows` | Raw row JSON, classification, validation messages and links to materialized records. |

## 4. Source-column mapping

| CSV column(s) | CIMS target | Rule |
|---|---|---|
| `Year`, `Inventoryid` | `inventory_registrations.source_year`, `source_inventory_id` | annual registration key |
| `Verksamhet`, `Organisation`, `Orgid` | `departments` | normalize once; retain source organization ID |
| `mapp`, `fast`, `building`, `floor` | `locations` | hierarchy metadata |
| `Room`, `Roomid`, `RoomDB`, `RoomBarcodeId` | `locations` or a `USER` sub-location | personal destinations are users; `On top of locker chem store` remains a room |
| `Storage`, `Storageid`, `StorageBarcodeId` | `sub_locations` | terminal path; becomes `USER` when the barcode is a confirmed user code, otherwise `STORAGE` |
| `Kommentar` | `inventory_registrations.comment_text` | product/registration-level comment |
| `Klaraid` | `compound.cims_id` | primary compound match key |
| `prefix`, `prodnam` | `compound.name_prefix`, `compound.name` | preserve components verbatim in staging and normalized Unicode in CIMS |
| `Egetnamn` | `inventory_registrations.local_name` | registration-local display name |
| `cas` | `compound.cas_number` | trim the CSV protection apostrophe before normalization; retain raw value in staging |
| `Reach`, `indexnr`, `Internnummer` | `compound` | regulatory/local reference metadata |
| `kasserad` | `inventory_registrations.discarded_at` | date applies to the whole product registration |
| `transtyp` | bottle creation/classification | `Inventering`/`Inköp` create bottles; the other three types do not |
| `transid` | `bottles.source_transaction_id` | source/current-year metadata, not permanent bottle identity |
| `Barcode` | `bottles.bottle_id` | stable bottle key; missing -> `TMP-{transid}` |
| `amount`, `unit` | `bottles.quantity_value`, `quantity_unit` | decimal/text; NULL remains NULL |
| `normalisedamount`, `normalicedunit` | `bottles.normalized_quantity_*` | preserve the source category even though the PDF describes this as liter/kg normalization |
| `antal` | `bottles.item_count` | used for gas/aerosol registrations |
| `Supplierid`, `Supplier` | `suppliers` -> `bottles.supplier_id` | normalize; ID `0`/missing supplier needs a warning or explicit unknown supplier |
| `Beställare` | `bottles.purchaser_reference` | preserve the source reference; do not infer a `users` FK from the current two-letter values |
| `artnr` | `bottles.article_number` | preserve as entered; the current snapshot has no populated values |
| `conc` | `bottles.concentration` | preserve source text; parse into a structured concentration only in a later reviewed model |
| `pack_size`, `pack_unit` | `bottles.package_size`, `package_unit` | preserve source values without guessing numeric/unit semantics; currently blank |
| `quality` | `bottles.quality` | preserve source text; currently blank |
| `batch` | `bottles.batch_number` | preserve user-entered reference |
| `bastfore` | `bottles.expiry_raw`/`expiry_date` | `0` -> raw value retained and parsed date stays NULL until confirmed |
| `Fritext` | `bottles.free_text` | transaction-level text |
| `Discarded` | `bottles.discarded_at` and status | import as `DISCARDED`; never delete |
| `Importland` | `bottles.import_country` | preserve raw country |
| `Egenskap` | `bottles.location_type` -> `location_types` | exact Swedish-to-English mapping in section 2.5; blank bottle values stay NULL and warning-visible |

Every one of the 48 CSV columns is also preserved in `import_staging_rows.raw_row`, so a future field can be migrated without another historical export.

## 5. Import pipeline

### Phase 0 - resolve the remaining source contract

Before the first production import:

1. Confirm that `bastfore='0'` means "not specified/no expiry date".
2. Confirm whether a non-NULL `kasserad` on a registration should force all linked transactions to `DISCARDED`; it currently appears without `Discarded` on 52 rows, predominantly placement-only rows.
3. Confirm user additions/aliases for `r1706 Klingegård, Fredrik`, `r7135 Ranty, Emma`, `r1719 Scobie/Scobie, Martin`, and the nine `Temporary users|...` storage codes.
4. Confirm how the eight storage IDs without `StorageBarcodeId` should be labelled in the scanner UI. Use `Storageid` until then.
5. Confirm the warning-only workflow for the 730 bottle rows whose `Egenskap` is blank; do not infer a value from room/storage.
6. Confirm that the CSV is the inventory authority and the workbook is chemistry supplementation only.

### Phase 1 - database and FastAPI foundation

1. Create `CIMS` with InnoDB and `utf8mb4` (`CIMS_schema.sql`).
2. Add SQLAlchemy 2 models and Alembic migrations matching the DDL.
3. Seed all 12 `location_types`, including each exact Swedish source label and English display name.
4. Load/merge users, departments, suppliers, locations and sub-locations.
5. Implement transactional service methods; keep FastAPI route handlers thin.
6. Add Pydantic request/response validation, environment-based configuration, structured logging, authentication and authorization.
7. Run compound/bottle mutations under row locks (`SELECT ... FOR UPDATE`) and write the event row in the same transaction.

**Deliverable:** migrated database, authenticated FastAPI health and basic resource endpoints.

### Phase 2 - CSV importer and workbook supplement

1. Build a command-line importer and authenticated admin import API.
2. Decode the CSV explicitly as Windows-1252; require exactly the 48 expected headers, semicolon delimiter, and LF-compatible line endings.
3. Compute SHA-256 and reject an exact duplicate file without explicit reprocessing.
4. Stage every row as Unicode JSON before creating/updating domain tables.
5. Validate and classify rows:
   - `Inventering`/`Inköp`: one bottle (placeholder if `Barcode` is blank);
   - `Max lagrad mängd`: update the annual registration max;
   - `rumsplacering`: seed/update a registration at a room, without a bottle;
   - `Skåpslacering`: seed/update the storage destination/placement metadata, without a bottle.
6. Upsert in dependency order: department/user/supplier -> location/sub-location -> compound -> annual registration -> bottle -> event/staging links. If `StorageBarcodeId` matches a confirmed user code, create one `USER` sub-location and retain the storage source ID; do not also create a `STORAGE` row for it. Map a populated bottle `Egenskap` through `location_types.source_label_sv`.
7. Match compounds by `Klaraid`; do not merge by name/CAS.
8. Match physical bottles by `Barcode`. Do not match new bottle identity by annual `Inventoryid` or `transid`.
9. Assign the 86 deterministic placeholder IDs from `transid`; error if a bottle row has neither barcode nor `transid`.
10. Materialize imported `Discarded` dates as `DISCARDED`; create an `IMPORTED` audit event that records source placement and status.
11. Run a separate read-only workbook supplement job for structure/molecular-weight/EG data by `Klaraid`.
12. Provide a dry run and final report with row classifications, placeholder IDs, source mismatches, new/updated bottles, user aliases, blank/unknown `Egenskap`, discard counts, and errors.

No domain table is partially committed on a failed row batch. A warning may be committed only when the warning is explicitly represented in the import report/staging state; errors are not converted to success-shaped outcomes.

**Deliverable:** repeatable, audited CSV import plus an optional Excel chemistry supplement.

### Phase 3 - basic inventory UI

1. React/TypeScript shell and login.
2. Compound search/list with CIMS ID, name, CAS, structure thumbnail, and bottle counts.
3. Compound detail with every bottle's barcode, quantity/unit, current room/sub-location or user, status, expiry, supplier and comments.
4. "List all bottles" view with filters for compound, location, sub-location, user, status, location type, department, supplier, unit and expiry.
5. Bottle detail with source registration and event history.
6. Visible data-quality states for missing barcode, missing structure, no storage barcode, unclassified location type and unresolved user aliases.

### Phase 4 - inventory operations

1. Register a compound and one or more bottles.
2. Add a bottle to an existing compound/annual registration.
3. Move a bottle by selecting a `sub_locations` destination.
4. Expose checkout and check-in as validated move operations to a `USER` or room/storage sub-location.
5. Replace a placeholder bottle ID with a real barcode and cascade the PK update.
6. Discard/restore while retaining the record and history.
7. Adjust quantity with a mandatory reason and event.
8. Keep `location_type` independent of moves; a category change is an explicit, authenticated edit and never a side effect of checkout, check-in or storage movement.

### Phase 5 - structure editor and search

1. Add a structure editor to create/edit workflows.
2. Parse and standardize with RDKit in the FastAPI service.
3. Store the exact source SMILES separately from canonical SMILES, InChIKey and fingerprints.
4. Import failure of one structure must not fail the inventory record; record `INVALID`/`UNSUPPORTED` with the error.
5. Implement exact, fingerprint-shortlisted substructure, and similarity search.
6. Generate structure thumbnails.

MySQL stores structure data but is not the chemical search engine.

### Phase 6 - hardening and rollout

1. Add importer tests for encoding, all 48 headers, all five transaction types, blank barcodes, all 12 `Egenskap` mappings, blank classifications, stable annual re-import, discarded dates, placement-only records, missing storage barcode and user aliases.
2. Add lifecycle tests for checkout concurrency, barcode replacement, moves, explicit classification edits, quantity changes and discard retention.
3. Import the 23,054-row CSV and chemistry supplement into a staging database.
4. Reconcile CSV/workbook-only barcode and KLARA-ID differences; expected source differences must be reviewed, not silently merged.
5. Test backups and restoration, monitoring and operational logs.
6. Run user acceptance testing before general availability.

## 6. Suggested FastAPI surface

- `GET /api/compounds` and `GET /api/compounds/{cims_id}`.
- `GET /api/compounds/{cims_id}/bottles`.
- `POST /api/compounds` and `POST /api/compounds/{cims_id}/bottles`.
- `GET /api/bottles` and `GET /api/bottles/{bottle_id}`.
- `POST /api/bottles/{bottle_id}/checkout`, `/checkin`, `/move`, `/discard`, `/restore`, `/barcode`, and `/location-type`.
- `GET /api/bottles/{bottle_id}/events`.
- `GET /api/locations` and `GET /api/sub-locations`.
- `GET /api/location-types`.
- `GET /api/users` (inventory administrators only).
- `POST /api/search/structure`.
- `POST /api/imports/inventory/validate` and `/api/imports/inventory/commit`.
- `POST /api/imports/chemistry/validate` and `/api/imports/chemistry/commit`.

All list routes are paged, all mutation routes are authenticated, and mutating inventory/import operations require an administrator role.

## 7. Decisions that remain explicit

1. Confirm `bastfore=0` as no expiry.
2. Decide how product-level `kasserad` maps to linked bottle status.
3. Approve/add the missing CSV-derived users and the Scobie alias, including the nine temporary-user paths.
4. Decide the review/UI workflow for the 730 bottle rows with blank `Egenskap`.
5. Confirm CSV inventory authority versus workbook chemistry supplementation.
6. Decide whether authoritative identity comes only from `CIMS_users.txt`/manual review or a future directory service.

## 8. Recommended first milestone

Start with the location/sub-location model and the 23,054-row CSV importer, not the structure editor. The first acceptance criterion is that every CSV row is staged and classified, all 22,877 bottle rows materialize (22,791 barcodes plus 86 placeholders), the 12 populated `Egenskap` values map to English classifications while 730 blank bottle values remain visible as warnings, and all 247 source discard dates remain auditable. The resulting live/discarded inventory must be browsable by compound and unified sub-location.
