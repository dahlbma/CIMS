# CIMS - implementation plan and data model

Backend: Python + FastAPI, SQLAlchemy/Alembic and a local MySQL 8.0+ database named `CIMS`. Frontend: React + TypeScript. The companion file `CIMS_schema.sql` contains the initial DDL.

## 1. Source files and verified import facts

### 1.1 Primary inventory source: the 2026 CSV

`import/CBCSINVENTORY_2026-10-28-123400_2026.csv` is the primary migration source. It is a 41-column, semicolon-separated, single-byte/Windows-1252-style export with CRLF line endings. The importer must decode it explicitly (or detect the encoding), then write UTF-8 JSON/database values; it must not pass the bytes through as UTF-8.

The accompanying `import/explanation_Registreringsuppgifter.pdf` describes every CSV column. The file contains **22,954 data rows** for year 2026:

- **Compounds:** 14,399 distinct `Klaraid` values. `Klaraid` remains the carried-over CIMS compound identifier.
- **Registrations:** 16,078 distinct `Inventoryid` values. An inventory registration is the annual registration of one KLARA product at one organization and room; it can own several transactions.
- **Physical-bottle rows:** 22,777 rows have `transtyp='Inventering'` (20,027) or `transtyp='Inköp'` (2,750). Of these, 22,691 have a unique `Barcode`; the remaining 86 `Inventering` rows have no barcode and become placeholder bottles.
- **Non-bottle rows:** 50 `Max lagrad mängd`, 98 `rumsplacering`, and 29 `Skåpsplacering` rows. These update registration/location metadata or are retained as placement-only staging records; they do not create bottles.
- **Transaction identity:** 22,856 rows have a unique `transid`; only the 98 `rumsplacering` rows lack one. `Inventoryid` and `transid` are recreated during a yearly copy, so they are source metadata, not permanent physical-bottle identities. `Barcode` survives yearly copying and is the stable bottle key.
- **Current-location hierarchy:** 34 `Roomid` values are consistent with their `Room` labels. There are 1,700 distinct `Storageid` values; 1,693 have a `StorageBarcodeId`. Seven storage IDs, on 35 rows, have no storage barcode and remain addressable by stable KLARA `Storageid`.
- **Discard status:** 222 rows have a transaction `Discarded` date; 147 rows carry the product-level `kasserad` date. The importer must preserve these as discarded history rather than dropping them.
- **Users:** 690 rows have `floor='Users CIMS'`. They comprise 654 personal-destination rows and the 36-row physical room `On top of locker chem store`. Fifteen personal destinations use `RoomBarcodeId` values such as `r1697` as their user code. Another five users appear as `Temporary users|...` storage paths under A5300, where `StorageBarcodeId` is their user code.
- `Storage` is a full, pipe-delimited path (`L04|64c`, `Chemistry fridge 1|Box F2`, and so on). It is kept as one terminal sub-location path in CIMS; splitting every level is not required for the first release.

The CSV now supplies richer, operational data that must be stored: `Inventoryid`, `transid`, normalized amount/unit, supplier, batch, free text, import country, placement records, and discarded dates. It does not contain SMILES, molecular weight, or the old EG number.

### 1.2 Supplemental chemistry source: the older workbook

`import/KLARA_2026-11-24_1023.xlsx` contains the older 22-column view with **22,765 rows** and 14,384 distinct KLARA IDs. It remains useful for chemistry-only fields (`Smiles`, molecular weight, and `EG-nummer`) that are absent from the CSV. It must not be loaded independently as a second current-inventory snapshot.

The two files are snapshots rather than byte-identical copies:

- The CSV has 64 KLARA IDs absent from the workbook and the workbook has 49 absent from the CSV.
- The CSV has 22,691 distinct bottle barcodes; 239 are CSV-only and 72 workbook barcodes are absent from the CSV. The discarded rows in the CSV are part of its richer history.
- The workbook's seven duplicated barcodes are not duplicated in the CSV. The CSV barcode set is unique.

Use the CSV as the authoritative current migration inventory. Join the workbook chemistry supplement by `Klaraid`/`KLARA id`; create current inventory only from CSV bottle rows. An unmatched workbook-only compound may be retained as a source staging record for review, but must not silently recreate a missing bottle.

### 1.3 User file

`import/CIMS_users.txt` supplies 24 well-formed `user_code display_name` pairs plus incomplete/manual lines. The CSV is more authoritative for personal-location codes in this snapshot:

- `Klingegård, Fredrik` has `RoomBarcodeId='r1706'`, but the user file currently contains the name without a code.
- `Ranty, Emma` has `RoomBarcodeId='r7135'`, but is absent from the user file.
- The CSV's `Scobie, Martin` corresponds to `r1719 Scobie` in the user file.

The importer creates user-sub-location candidates from personal `Room` destinations and from storage records whose `StorageBarcodeId` is a confirmed user code. It reports aliases/new users for confirmation rather than silently treating every `r...` barcode as a person. `On top of locker chem store` remains a room. The five `Temporary users|...` rows are merged into `USER` sub-locations rather than duplicated as both storage and user records.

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
- supplier, batch, item count, expiry, free text, and import country;
- the annual inventory registration;
- its current sub-location;
- its required `location_type`;
- current status and discard date.

### 2.4 Locations, sub-locations and users

`locations` and `sub_locations` are separate:

1. `locations` is the physical room or logical parent destination. Physical source rooms store `Room`, `Roomid`, `RoomBarcodeId`, `RoomDB`, and the site/building/floor hierarchy. Personal-room source IDs are retained on their `USER` sub-location instead.
2. `sub_locations` is a scannable destination inside a location. It covers:
   - a `STORAGE` record from `Storage`, `Storageid`, and `StorageBarcodeId`;
   - a synthetic `ROOM` record for a bottle placed directly in a room without a storage path;
   - a `USER` record linked one-to-one to `users.user_code`, sourced either from a personal room barcode or a confirmed user-code `StorageBarcodeId`.

Every bottle references one current `sub_location_id`; the parent `locations` row is reached through that FK. This gives room moves, storage moves and checkout to a user the same core operation: change `sub_location_id`.

Personal CSV room destinations are materialized as `USER` sub-locations under the logical `Users CIMS` location. `Temporary users|...` storage destinations are materialized as `USER` sub-locations under their real physical room, with both `source_storage_id` and the user-code barcode retained. Other physical `Storage` destinations are `STORAGE` sub-locations. A missing storage barcode is allowed; `source_storage_id` remains the stable import key.

### 2.5 `location_type`

`bottles.location_type` records the storage restriction/category of the bottle. Initial controlled values are:

- `FRIDGE`
- `FREEZER`
- `ORGANIC`
- `ACID`
- `INORGANIC`
- `B_CLASS`

`location_types` is a lookup table, so values can be added by data migration rather than changing an enum. The CSV does not contain an explicit classification column. Initial values must come from a reviewed room/sub-location mapping (for example, a confirmed `a5250-Fridge -> FRIDGE` mapping); leave `location_type` NULL and report the row when no authoritative mapping exists. Do not infer a strict safety restriction silently from a free-text label.

`location_type` is a bottle property, not a replacement for its current room/sub-location and not the same field as `sub_locations.kind`.

### 2.6 Status and audit

`bottles.status` is the current operational state: `AVAILABLE`, `CHECKED_OUT`, `DISCARDED`, or `MISSING`.

- A bottle at a `USER` sub-location is `CHECKED_OUT`; storage or room sub-locations produce `AVAILABLE`.
- Checkout is a move to a user sub-location. Check-in is a move to a room/storage sub-location.
- `Discarded` is imported as `DISCARDED` with its source date. A normal UI discard action requires a reason and never deletes the bottle.
- `Kasserad` is applied at `inventory_registrations` level as the whole registration's closure date. If it also implies all linked bottles are discarded, the importer creates corresponding bottle/audit state during a reviewed migration step.
- `DISCARDED` and `MISSING` bottles keep their last sub-location.
- Registration, moves, checkout, check-in, discard, restore, barcode replacement, comment and quantity changes append `bottle_events` in the same transaction.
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
| `location_types` | Controlled bottle storage-restriction codes. |
| `inventory_registrations` | Annual `Inventoryid` registration and max-storage policy. |
| `bottles` | One physical container; barcode, current sub-location, status, quantity and operational metadata. |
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
| `batch` | `bottles.batch_number` | preserve user-entered reference |
| `bastfore` | `bottles.expiry_raw`/`expiry_date` | `0` -> raw value retained and parsed date stays NULL until confirmed |
| `Fritext` | `bottles.free_text` | transaction-level text |
| `Discarded` | `bottles.discarded_at` and status | import as `DISCARDED`; never delete |
| `Importland` | `bottles.import_country` | preserve raw country |

Every CSV column is also preserved in `import_staging_rows.raw_row`, so a future field can be migrated without another historical export.

## 5. Import pipeline

### Phase 0 - resolve the remaining source contract

Before the first production import:

1. Confirm that `bastfore='0'` means "not specified/no expiry date".
2. Confirm whether a non-NULL `kasserad` on a registration should force all linked transactions to `DISCARDED`; it currently appears without `Discarded` on 52 rows, predominantly placement-only rows.
3. Confirm the user additions/aliases for `r1706 Klingegård, Fredrik`, `r7135 Ranty, Emma`, and `r1719 Scobie/Scobie, Martin`, plus merging the five `Temporary users|...` storage codes into their matching user sub-locations.
4. Confirm how the seven storage IDs without `StorageBarcodeId` should be labelled in the scanner UI. Use `Storageid` until then.
5. Approve the initial room -> `location_type` mapping. A missing/unapproved mapping remains NULL and warning-visible.
6. Confirm that the CSV is the inventory authority and the workbook is chemistry supplementation only.

### Phase 1 - database and FastAPI foundation

1. Create `CIMS` with InnoDB and `utf8mb4` (`CIMS_schema.sql`).
2. Add SQLAlchemy 2 models and Alembic migrations matching the DDL.
3. Seed the six initial `location_types`.
4. Load/merge users, departments, suppliers, locations and sub-locations.
5. Implement transactional service methods; keep FastAPI route handlers thin.
6. Add Pydantic request/response validation, environment-based configuration, structured logging, authentication and authorization.
7. Run compound/bottle mutations under row locks (`SELECT ... FOR UPDATE`) and write the event row in the same transaction.

**Deliverable:** migrated database, authenticated FastAPI health and basic resource endpoints.

### Phase 2 - CSV importer and workbook supplement

1. Build a command-line importer and authenticated admin import API.
2. Decode the CSV as the detected/confirmed single-byte encoding; require the 41 expected headers and semicolon delimiter.
3. Compute SHA-256 and reject an exact duplicate file without explicit reprocessing.
4. Stage every row as Unicode JSON before creating/updating domain tables.
5. Validate and classify rows:
   - `Inventering`/`Inköp`: one bottle (placeholder if `Barcode` is blank);
   - `Max lagrad mängd`: update the annual registration max;
   - `rumsplacering`: seed/update a registration at a room, without a bottle;
   - `Skåpsplacering`: seed/update the storage destination/placement metadata, without a bottle.
6. Upsert in dependency order: department/user/supplier -> location/sub-location -> compound -> annual registration -> bottle -> event/staging links. If `StorageBarcodeId` matches a confirmed user code, create one `USER` sub-location and retain the storage source ID; do not also create a `STORAGE` row for it.
7. Match compounds by `Klaraid`; do not merge by name/CAS.
8. Match physical bottles by `Barcode`. Do not match new bottle identity by annual `Inventoryid` or `transid`.
9. Assign the 86 deterministic placeholder IDs from `transid`; error if a bottle row has neither barcode nor `transid`.
10. Materialize imported `Discarded` dates as `DISCARDED`; create an `IMPORTED` audit event that records source placement and status.
11. Run a separate read-only workbook supplement job for structure/molecular-weight/EG data by `Klaraid`.
12. Provide a dry run and final report with row classifications, placeholder IDs, source mismatches, new/updated bottles, user aliases, unmapped `location_type` rows, discard counts, and errors.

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
8. Enforce the reviewed `location_type` compatibility rule at move/check-in time.

### Phase 5 - structure editor and search

1. Add a structure editor to create/edit workflows.
2. Parse and standardize with RDKit in the FastAPI service.
3. Store the exact source SMILES separately from canonical SMILES, InChIKey and fingerprints.
4. Import failure of one structure must not fail the inventory record; record `INVALID`/`UNSUPPORTED` with the error.
5. Implement exact, fingerprint-shortlisted substructure, and similarity search.
6. Generate structure thumbnails.

MySQL stores structure data but is not the chemical search engine.

### Phase 6 - hardening and rollout

1. Add importer tests for encoding, all five transaction types, blank barcodes, stable annual re-import, discarded dates, placement-only records, missing storage barcode and user aliases.
2. Add lifecycle tests for checkout concurrency, barcode replacement, move/location-type validation, quantity changes and discard retention.
3. Import the 22,954-row CSV and chemistry supplement into a staging database.
4. Reconcile CSV/workbook-only barcode and KLARA-ID differences; expected source differences must be reviewed, not silently merged.
5. Test backups and restoration, monitoring and operational logs.
6. Run user acceptance testing before general availability.

## 6. Suggested FastAPI surface

- `GET /api/compounds` and `GET /api/compounds/{cims_id}`.
- `GET /api/compounds/{cims_id}/bottles`.
- `POST /api/compounds` and `POST /api/compounds/{cims_id}/bottles`.
- `GET /api/bottles` and `GET /api/bottles/{bottle_id}`.
- `POST /api/bottles/{bottle_id}/checkout`, `/checkin`, `/move`, `/discard`, `/restore`, and `/barcode`.
- `GET /api/bottles/{bottle_id}/events`.
- `GET /api/locations` and `GET /api/sub-locations`.
- `GET /api/users` (inventory administrators only).
- `POST /api/search/structure`.
- `POST /api/imports/inventory/validate` and `/api/imports/inventory/commit`.
- `POST /api/imports/chemistry/validate` and `/api/imports/chemistry/commit`.

All list routes are paged, all mutation routes are authenticated, and mutating inventory/import operations require an administrator role.

## 7. Decisions that remain explicit

1. Confirm `bastfore=0` as no expiry.
2. Decide how product-level `kasserad` maps to linked bottle status.
3. Approve/add the missing CSV-derived users and the Scobie alias.
4. Approve the room/sub-location -> `location_type` mapping.
5. Confirm CSV inventory authority versus workbook chemistry supplementation.
6. Decide whether authoritative identity comes only from `CIMS_users.txt`/manual review or a future directory service.

## 8. Recommended first milestone

Start with the location/sub-location model and the 22,954-row CSV importer, not the structure editor. The first acceptance criterion is that every CSV row is staged and classified, all 22,777 bottle rows materialize (22,691 barcodes plus 86 placeholders), all 222 source discard dates remain auditable, and the resulting live/discarded inventory can be browsed by compound and unified sub-location.
