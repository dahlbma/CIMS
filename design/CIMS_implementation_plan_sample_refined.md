# CIMS - implementation plan and data model

Backend: Python + FastAPI, SQLAlchemy/Alembic and a local MySQL 8.0+ database named `CIMS`. Frontend: React + TypeScript. The companion file `CIMS_schema.sql` contains the initial DDL.

## 1. Source files and verified import facts

### 1.1 Primary inventory source: the 2026 CSV

`import/CBCS-YEARINVENTORY_2026-12-03-123400_2026.csv` is the primary migration source. It is a 48-column, semicolon-separated Windows-1252 export with LF line endings. The importer must decode it explicitly, then write Unicode JSON/database values; it must not pass the bytes through as UTF-8.

The accompanying `import/explanation_Registreringsuppgifter.pdf` describes the original columns A-AO (41 columns). The replacement file adds `Beställare`, `artnr`, `conc`, `pack_size`, `pack_unit`, `quality` and `Egenskap`, which are part of the importer contract even though the PDF does not yet document them. The file contains **23,054 data rows** for year 2026:

- **Compounds:** 14,462 distinct `Klaraid` values. `Klaraid` remains the carried-over CIMS compound identifier.
- **Registrations:** 16,151 distinct `Inventoryid` values. An inventory registration is the annual registration of one KLARA product at one organization and room; it can own several transactions.
- **Physical-bottle rows:** 22,877 rows have `transtyp='Inventering'` (19,837) or `transtyp='Inköp'` (3,040). Of these, 22,791 have a unique `Barcode` and materialize. The remaining 86 `Inventering` rows have no barcode, receive a deterministic candidate `TMP-{transid}` reference in staging, and remain in `import_staging_rows` until a real barcode is supplied.
- **Non-bottle rows:** 50 `Max lagrad mängd`, 98 `rumsplacering`, and 29 `Skåpslacering` rows. These update registration/location metadata or are retained as placement-only staging records; they do not create bottles.
- **Transaction identity:** 22,956 rows have a unique `transid`; only the 98 `rumsplacering` rows lack one. `Inventoryid` and `transid` are recreated during a yearly copy, so they are source metadata, not permanent physical-bottle identities. `Barcode` survives yearly copying and is the stable bottle key.
- **Current-location hierarchy:** 36 `Roomid` values are consistent with their `Room` labels. There are 1,701 distinct `Storageid` values; 1,693 have a `StorageBarcodeId`. Eight storage IDs, on 37 rows, have no storage barcode and remain addressable by stable KLARA `Storageid`.
- **Bottle classification:** 22,147 bottle rows have one of 12 `Egenskap` values; each populated value becomes that bottle's single `location_type`. Of the 730 blank rows, 308 are at 119 physical destinations whose other classified bottles all have the same type and are safely inferred. The remaining 422 comprise 331 bottles at mixed-type physical destinations, 45 at physical destinations with no populated type, and 46 at `USER` destinations. The two populated `Egenskap` values on `Max lagrad mängd` rows are retained in staging but do not create bottles.
- **Destination compatibility:** 73 physical `Storageid` values and two direct-room `Roomid` values contain more than one populated `Egenskap`. Those destinations accept all distinct types reported by their barcoded classified bottles; the populated bottle classifications are not conflicts. The 331 blank bottles at these destinations materialize with NULL `location_type` and can be classified on a later qualifying move. The 13 destinations with no known type contain 45 blank bottles, of which 20 have barcodes and materialize with NULL; 46 blank bottles are at users, of which 31 have barcodes and materialize with NULL. Thus all 22,791 barcoded bottles materialize, including 382 with NULL type, while the 86 barcode-less bottle rows remain staged.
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

`import/CIMS_users.txt` supplies 32 well-formed semicolon-separated `user_code;display_name` pairs. Of these, 31 are inventory identities and one (`cims`) is the local application account:

- `r1706 Klingegård, Fredrik` and `r7135 Ranty, Emma` are added from the personal-room destinations.
- Missing temporary-user codes are added with the exact source text after `Temporary users|`: `r7492 Florian Bonder`, `r7493 Salome Lebeau`, `r7559 Chloe Bruel`, `r7560 Elisa Brabant`, and `r7561 Solene Deru`.
- Temporary-user names use the exact text after `Temporary users|`, including `r7480 Rahul Upadhyay`, `r7565 Sanchali Gadade`, and `r7567 Oliver Fuller`. The CSV's `Scobie, Martin` remains an alias for the configured `r1719 Scobie`.

The importer creates user-sub-location candidates from the 16 personal `Room` destinations and from the nine `Temporary users|...` storage records whose `StorageBarcodeId` is a confirmed user code. It does not silently treat every `r...` barcode as a person. `On top of locker chem store` remains a room even though its floor is `Users CIMS`; its `r1700` barcode is a room barcode. Temporary-user storage records are merged into `USER` sub-locations rather than duplicated as both storage and user records.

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

`bottles` represents a physical container. For a barcoded CSV row, `bottle_id = Barcode`. Each of the 86 label-less `Inventering` rows receives a deterministic candidate such as `TMP-2843384` in staging and `is_placeholder_id=1`, but is not inserted into `bottles` until its real barcode is available. Source row preservation and audit remain in `import_staging_rows`.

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

`Egenskap` is bottle/placement-specific, not a compound property. Multiple
bottles with the same `Klaraid` may legitimately have different `location_type`
values because they represent separate containers in different or differently
configured placements. No compound-level constraint or inherited default is
applied.

### 2.4 Locations, sub-locations and users

`locations` and `sub_locations` are separate:

1. `locations` is the physical room or logical parent destination. Physical source rooms store `Room`, `Roomid`, `RoomBarcodeId`, `RoomDB`, and the site/building/floor hierarchy. Personal-room source IDs are retained on their `USER` sub-location instead.
2. `sub_locations` is a scannable destination inside a location. It covers:
   - a `STORAGE` record from `Storage`, `Storageid`, and `StorageBarcodeId`;
   - a synthetic `ROOM` record keyed by the source `Roomid` for a bottle placed directly in a room without a storage path;
   - a `USER` record linked one-to-one to `users.user_code`, sourced either from a personal room barcode or a confirmed user-code `StorageBarcodeId`.

Every bottle references one current `sub_location_id`; the parent `locations` row is reached through that FK. This gives room moves, storage moves and checkout to a user the same core operation: change `sub_location_id`.

`sub_location_location_types` is a many-to-many table between physical `sub_locations` and the `location_types` accepted at that destination. A `ROOM` or `STORAGE` may accept one or more types; a `USER` has no entries because it is an unrestricted destination. The following invariant applies to every live bottle placement:

- Every materialized bottle has at most one `bottles.location_type`. It may be NULL only for an imported barcoded bottle whose source `Egenskap` was blank and could not be safely inferred.
- If the destination `kind` is `USER`, any bottle may be placed there regardless of its type.
- Otherwise, a classified bottle requires `sub_location_location_types` to contain the exact pair (`sub_location_id`, `bottles.location_type`).
- An imported NULL-type bottle may retain its current source placement. On its first move to a physical destination with exactly one accepted type, the destination type is assigned to the bottle in the same transaction. A multi-type or untyped destination requires an explicit classification. Moving the bottle to another `USER` keeps its type NULL.
- A bottle without a source barcode never becomes a live bottle solely through the placeholder ID; it remains staged until the real barcode is supplied.

The importer and FastAPI service must enforce this rule for registration, import commit, checkout, check-in, and every move. MySQL cannot express this cross-table predicate with an ordinary check constraint, so the write service is authoritative and defensive database triggers should reject invalid bottle inserts/updates and destination type changes while incompatible bottles remain. UI filtering is convenience only and never a substitute for server validation.

Personal CSV room destinations are materialized as `USER` sub-locations under the logical `Users CIMS` location. `Temporary users|...` storage destinations are materialized as `USER` sub-locations under their real physical room, with the literal prefix removed from the display name, and with both `source_storage_id` and the user-code barcode retained. Other physical `Storage` destinations are `STORAGE` sub-locations. A missing storage barcode is allowed; `source_storage_id` remains the stable import key, and the scanner/API display label is `Storageid` while `barcode` is NULL.

During the initial migration, every populated barcoded bottle `Egenskap` maps directly to that bottle's non-NULL `location_type`. A physical source destination receives a `sub_location_location_types` entry for every distinct mapped type used by materialized bottles there, so a destination can validly contain several bottle classifications.

A blank `Egenskap` is inferred only when all populated bottle rows at that physical destination map to exactly one CIMS code. The blank bottle inherits that destination code. The raw source value remains blank in `import_staging_rows.raw_row`, and the target classification plus its `INFERRED_FROM_SUB_LOCATION` provenance is recorded in staging/import audit output.

This migration-only rule resolves 308 blank bottle rows across 119 physical destinations. Of these, 281 have source barcodes and materialize with the inferred value; 27 remain staged only because their barcode is missing. It does not apply to `USER` destinations because users intentionally have no accepted-type set, and it does not apply to an unknown nonblank source label.

Multiple bottle types at one source destination are not a bottle-classification conflict. All 1,221 barcoded bottles at the 75 mixed destinations materialize: 890 retain populated source `Egenskap` and 331 retain NULL for later classification. Three barcode-less bottles at those destinations remain staged. A type must not be inferred from the room or storage name.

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

In the current file, 22,147 bottle rows map explicitly to one of the 12 values. Of the 730 rows with blank `Egenskap`, 281 barcoded rows inherit an unambiguous physical destination type and 27 barcode-less rows retain that inference in staging. Another 382 blank barcoded rows materialize with NULL `location_type`; the remaining 40 blank barcode-less rows remain staged. Unknown values in a future file are retained in staging and reported rather than silently mapped.

`location_type` is shared by bottles and destination compatibility rows through the same lookup. It is stored once on `bottles`, not on `compound`; multiple bottles with one `cims_id` may have different values. It is distinct from `sub_locations.kind`: `kind` identifies the destination shape (`ROOM`, `STORAGE`, or `USER`), while `location_type` identifies a bottle's storage category.

### 2.6 Status and audit

`bottles.status` is the current operational state: `AVAILABLE`, `CHECKED_OUT`, `DISCARDED`, or `MISSING`.

- A bottle at a `USER` sub-location is `CHECKED_OUT`; storage or room sub-locations produce `AVAILABLE`.
- Checkout is a move to a user sub-location. Check-in is a move to a room/storage sub-location.
- A move to a physical sub-location is accepted only when that destination has an accepted-type entry matching the bottle's `location_type`; moving or checking out to any `USER` is allowed regardless of the bottle's type.
- The `INFERRED_FROM_SUB_LOCATION` classification is used only during the initial import. A normal checkout, check-in, or move never changes a bottle's `location_type`.
- The placement rule is independent of status: `AVAILABLE`, `DISCARDED`, and `MISSING` do not bypass compatibility when a placement is created or changed.
- `Discarded` or non-NULL `kasserad` imports the linked bottle as `DISCARDED`. The bottle discard date uses `Discarded` when present and otherwise `kasserad`; the source date and reason are retained.
- `Kasserad` is also applied to `inventory_registrations.discarded_at` as the whole registration's closure date. A barcode-less source row remains in staging, but carries the registration and transaction discard metadata for later materialization.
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
| `sub_location_location_types` | Accepted bottle `location_type` values for physical destinations; a destination may have multiple rows, while users are unrestricted. |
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
| `Room`, `Roomid`, `RoomDB`, `RoomBarcodeId` | `locations` or a `USER`/`ROOM` sub-location | personal destinations are unrestricted users; physical `ROOM` destinations receive accepted-type rows for their materialized bottles |
| `Storage`, `Storageid`, `StorageBarcodeId` | `sub_locations` | terminal path; becomes an unrestricted `USER` for a confirmed user barcode, otherwise a `STORAGE` with one or more accepted bottle types |
| `Kommentar` | `inventory_registrations.comment_text` | product/registration-level comment |
| `Klaraid` | `compound.cims_id` | primary compound match key |
| `prefix`, `prodnam` | `compound.name_prefix`, `compound.name` | preserve components verbatim in staging and normalized Unicode in CIMS |
| `Egetnamn` | `inventory_registrations.local_name` | registration-local display name |
| `cas` | `compound.cas_number` | trim the CSV protection apostrophe before normalization; retain raw value in staging |
| `Reach`, `indexnr`, `Internnummer` | `compound` | regulatory/local reference metadata |
| `kasserad` | `inventory_registrations.discarded_at`, linked `bottles.status`/`discarded_at` | closes the registration and marks its linked materialized bottles `DISCARDED`; `Discarded` takes date precedence when both are populated |
| `transtyp` | bottle creation/classification | `Inventering`/`Inköp` create bottles; the other three types do not |
| `transid` | `bottles.source_transaction_id` | source/current-year metadata, not permanent bottle identity |
| `Barcode` | `bottles.bottle_id` | stable bottle key; missing means the row remains staged with candidate `TMP-{transid}` |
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
| `bastfore` | `bottles.expiry_raw`/`expiry_date` | `0` means no expiry date: preserve raw `0`, store parsed `expiry_date` as NULL |
| `Fritext` | `bottles.free_text` | transaction-level text |
| `Discarded` | `bottles.discarded_at` and status | import as `DISCARDED`; never delete |
| `Importland` | `bottles.import_country` | preserve raw country |
| `Egenskap` | `bottles.location_type` -> `location_types` | one exact value per bottle; a blank row is inferred only from an unambiguous physical destination, otherwise it remains staged; preserve the raw blank |

Every one of the 48 CSV columns is also preserved in `import_staging_rows.raw_row`, so a future field can be migrated without another historical export.

## 5. Import pipeline

### Phase 0 - resolved source contract

Resolved for the 2026 production import:

1. `bastfore='0'` means that the bottle has no expiry date. Preserve `0` in `expiry_raw` and store NULL in `expiry_date`.
2. A non-NULL `kasserad` closes the annual registration and marks every linked materialized bottle `DISCARDED`. The bottle's `Discarded` date wins when both source fields are populated; otherwise use `kasserad`.
3. Add or normalize CSV-derived users in `import/CIMS_users.txt`. The confirmed additions are `r1706 Klingegård, Fredrik`, `r7135 Ranty, Emma`, `r7492 Florian Bonder`, `r7493 Salome Lebeau`, `r7559 Chloe Bruel`, `r7560 Elisa Brabant`, and `r7561 Solene Deru`. Every temporary-user name is the exact text after `Temporary users|`; existing `r1719 Scobie` remains the intentional alias for `Scobie, Martin`.
4. Scanner/API display for a storage destination without `StorageBarcodeId` uses `Storageid` as its scan label until a final UI convention is chosen. Keep the original storage name and NULL barcode unchanged.
5. For blank `Egenskap` at a physical current sub-location with exactly one mapped populated type, copy that type to blank bottle rows, preserve the raw blank, and report `INFERRED_FROM_SUB_LOCATION`. This resolves 308 source rows: 281 materialize and 27 await barcodes in staging. It is not applied to `USER` destinations or normal runtime moves.
6. Import the 382 barcoded bottles whose type remains blank with NULL `location_type`. Keep the other 40 blank-type rows staged because their source barcode is missing.
7. Preserve all populated per-bottle types at the 73 multi-type `Storageid` values and two multi-type direct-room `Roomid` values. These destinations receive multiple accepted-type rows; do not change or consolidate the source bottle classifications.
8. The CSV is the inventory authority. The older workbook is chemistry supplementation only and must not create or replace current inventory bottles.

### Phase 1 - database and FastAPI foundation

1. Create `CIMS` with InnoDB and `utf8mb4` (`CIMS_schema.sql`).
2. Add SQLAlchemy 2 models and Alembic migrations matching the DDL.
3. Seed all 12 `location_types`, including each exact Swedish source label and English display name.
4. Load/merge users, departments, suppliers, locations and sub-locations. Add `sub_location_location_types` as the physical destination compatibility table; `USER` destinations are unrestricted. The service and triggers require every physical bottle's one type to be accepted by its destination.
5. Implement transactional service methods; keep FastAPI route handlers thin.
6. Add Pydantic request/response validation, environment-based configuration, structured logging, authentication and authorization.
7. Run compound/bottle mutations under row locks (`SELECT ... FOR UPDATE`), validate the placement invariant using the locked bottle and destination rows, and write the event row in the same transaction. Add the defensive database triggers described in section 2.4.

**Deliverable:** migrated database, authenticated FastAPI health and basic resource endpoints.

**Phase 1 implementation status (2026-12-08):**

- The `CIMS` database is imported and stamped at Alembic revision `20261208_0001`.
- SQLAlchemy 2 models cover all 14 domain/import tables; Alembic reports no schema drift against the local database.
- The 12 `location_types` and current users/locations/suppliers/sub-locations are loaded.
- FastAPI provides authenticated health, compound, bottle, event, location, sub-location, location-type and user routes plus an administrator-only atomic bottle move.
- Configuration is environment-based, Pydantic validates requests/responses, bearer API keys support `READER`/`ADMIN`, and request logs are structured JSON.
- Inventory moves lock the bottle, destination and accepted types, append the audit event in the same transaction, and validate destination compatibility. Application-level validation is in `backend/inventory.py`; all six defensive triggers are installed in the local CIMS database with `cims_user@localhost` as their CIMS-scoped definer.

### Phase 2 - CSV importer and workbook supplement

1. Build a command-line importer and authenticated admin import API.
2. Decode the CSV explicitly as Windows-1252; require exactly the 48 expected headers, semicolon delimiter, and LF-compatible line endings.
3. Compute SHA-256 and reject an exact duplicate file without explicit reprocessing.
4. Stage every row as Unicode JSON before creating/updating domain tables.
5. Validate and classify rows:
   - `Inventering`/`Inköp`: one bottle if `Barcode` is populated; otherwise retain the candidate row in staging only;
   - `Max lagrad mängd`: update the annual registration max;
   - `rumsplacering`: seed/update a registration at a room, without a bottle;
   - `Skåpslacering`: seed/update the storage destination/placement metadata, without a bottle.
6. Before committing domain rows, map every populated bottle `Egenskap` directly to that bottle's `location_type`. Materialize a physical destination's distinct set of mapped types in `sub_location_location_types`; mixed source destinations are valid. A blank `Egenskap` is set to the destination type only when exactly one populated type exists and no unknown type is present, and is recorded as `INFERRED_FROM_SUB_LOCATION`. A barcoded bottle whose type remains unresolved is materialized with NULL; a bottle without `Barcode` remains staged. Upsert in dependency order: department/user/supplier -> location/sub-location/accepted types -> compound -> annual registration -> bottle -> event/staging links. If `StorageBarcodeId` matches a confirmed user code, create one `USER` sub-location and retain the source storage ID; do not also create a `STORAGE` row for it.
7. Match compounds by `Klaraid`; do not merge by name/CAS.
8. Match physical bottles by `Barcode`. Do not match new bottle identity by annual `Inventoryid` or `transid`.
9. Retain deterministic candidate IDs `TMP-{transid}` for the 86 barcode-less source rows; keep them staged and error if a row has neither barcode nor `transid`.
10. Validate every prospective live placement. A `USER` destination accepts any bottle. A classified bottle at a physical destination must have its type accepted there. An imported barcoded NULL-type bottle may retain its current source placement. On a later move, the service assigns the type when the new physical destination has exactly one accepted type; otherwise the request supplies an explicit valid type or is rejected.
11. Materialize imported `Discarded` dates as `DISCARDED`; create an `IMPORTED` audit event that records source placement and status only after placement validation succeeds.
12. Run a separate read-only workbook supplement job for structure/molecular-weight/EG data by `Klaraid`.
13. Provide a dry run and final report with row classifications, placeholder IDs, source mismatches, new/updated bottles, user aliases, explicit and inferred classifications, remaining blank/unknown `Egenskap`, destination accepted-type sets, rejected physical placements, discard counts, and errors. The 2026 report must identify 22,791 materialized bottles, 382 live bottles with deferred NULL types, 308 inferred source rows (281 materialized and 27 staged), and 86 staged barcode-less rows.

No domain table is partially committed on a failed row batch. A warning may be committed only when the warning is explicitly represented in the import report/staging state; errors are not converted to success-shaped outcomes.

**Deliverable:** repeatable, audited CSV import plus an optional Excel chemistry supplement.

### Phase 3 - basic inventory UI

1. React/TypeScript shell and login.
2. Compound search/list with CIMS ID, name, CAS, structure thumbnail, and bottle counts.
3. Compound detail with every bottle's barcode, quantity/unit, current room/sub-location or user, status, expiry, supplier and comments.
4. "List all bottles" view with filters for compound, location, sub-location, user, status, location type, department, supplier, unit and expiry.
5. Bottle detail with source registration and event history.
6. Visible data-quality states for missing barcode, missing structure, no storage barcode, unclassified location type and unresolved user aliases.

**Phase 3 implementation status (2026-12-08):**

- Desktop-only Vite React/TypeScript application in `frontend/`.
- Username/password login exchanges local `.env` credentials for an in-memory API session token.
- Compound search/list, bottle count and structure-quality state are server-paged.
- Compound detail shows catalogue metadata and all live bottles with pagination.
- Bottle list supports compound, room, sub-location, user, status, location type, department, supplier, unit and expiry filters.
- Bottle detail shows source registration, supplier, quantity, comments, destination context and complete event history.
- Data-quality dashboard reports missing barcode, missing structure, missing storage barcode, NULL location type, staged rows and unresolved user aliases.
- Frontend build, lint and focused React tests validate the implementation.

### Phase 4 - inventory operations

1. Register a compound and one or more bottles.
2. Add a bottle to an existing compound/annual registration.
3. Move a bottle by selecting a `sub_locations` destination. For physical destinations, offer only `sub_locations` whose accepted-type set includes the bottle's `location_type`; always include `USER` destinations.
4. Expose checkout and check-in as validated move operations to a `USER` or room/storage sub-location. The server re-fetches and revalidates both rows under lock, regardless of the UI's filtered list.
5. Complete a staged barcode-less row with a real barcode, then materialize the bottle and link the staging row to it; no live placeholder primary key is used.
6. Discard/restore while retaining the record and history.
7. Adjust quantity with a mandatory reason and event.
8. Keep a populated `location_type` independent of ordinary moves; a category change is explicit and authenticated. The exception is a NULL-type legacy/imported bottle's first qualifying move: if the new physical destination has exactly one accepted type, atomically assign that type; if it has zero or multiple accepted types, the move must include an explicit type. Checkout to `USER` leaves NULL unchanged.

**Phase 4 implementation status (2026-12-09):**

- Administrators can register a compound with multiple bottles and add more
  bottles to an existing annual registration.
- Bottle detail provides validated move, checkout, check-in, discard/restore,
  quantity-adjustment and explicit location-type workflows.
- Destination compatibility and NULL-type assignment are re-fetched and
  checked under database locks in the API; a user checkout cannot classify
  an unclassified bottle.
- Staged barcode-less rows can be completed with a real barcode and are
  materialized from their source payload without creating a live
  placeholder key.
- Every write appends the corresponding bottle event and preserves the
  bottle record for discard/restore history.
- Focused backend and React tests, frontend lint and production build cover
  the completed workflows.

### Phase 5 - structure editor and search

The chemistry-only portion is implemented ahead of this phase:

- `KLARA_2026-11-24_1023.xlsx` is imported as a supplement keyed by
  `Klaraid`; it never creates inventory bottles.
- Exact source SMILES, canonical RDKit SMILES, InChI, InChIKey, Morgan
  fingerprint, molecular weight and EG/EC number are stored.
- The UI displays source/canonical SMILES and authenticated SVG structure
  images in compound list/detail views.
- A lazy-loaded Ketcher 3.21 editor is available from the desktop navigation
  and compound detail pages. It opens canonical (or fallback source) SMILES
  in standalone mode and exports current SMILES and Molfile text without
  requiring an Indigo server.
- Administrators can save Ketcher output to an existing CIMS compound; the
  FastAPI service standardizes it with RDKit and preserves the submitted
  source SMILES separately from canonical structure data.
- Exact, PatternFingerprint-shortlisted substructure, and Morgan/Tanimoto
  similarity search are available from the editor and return paged catalogue
  results.

1. Add a structure editor to create/edit workflows. Implemented as a
   standalone desktop drawing/editing page linked from new-compound and
   compound-detail workflows. Administrators can save editor output into an
   existing CIMS compound.
2. Parse and standardize with RDKit in the FastAPI service.
3. Store the exact source SMILES separately from canonical SMILES, InChIKey and fingerprints.
4. Import failure of one structure must not fail the inventory record; record `INVALID`/`UNSUPPORTED` with the error.
5. Implement exact, fingerprint-shortlisted substructure, and similarity search.
6. Generate structure thumbnails.

**Phase 5 implementation status (2026-12-09):**

- Existing workbook import, SVG thumbnails and Ketcher loading remain
  available through the same RDKit standardization path.
- `POST /api/compounds/{cims_id}/structure` atomically stores valid editor
  output as source SMILES, canonical SMILES, InChI/InChIKey and Morgan
  fingerprint data; invalid interactive input is rejected without replacing
  the stored structure.
- `POST /api/search/structure` supports exact canonical, PatternFingerprint
  prefiltered substructure, and thresholded Morgan/Tanimoto similarity
  searches. Every substructure candidate is rechecked with RDKit graph
  matching before it is returned.
- The desktop editor exposes save and paged search workflows for exact,
  substructure and similarity modes. New compound registration links
  directly into the editor workflow.
- Focused chemistry, API and React tests validate parsing, persistence and
  search behavior.

MySQL stores structure data but is not the chemical search engine.

### Phase 6 - hardening and rollout

1. Add importer tests for encoding, all 48 headers, all five transaction types, barcode-less staging, all 12 `Egenskap` mappings, blank-classification inheritance from one-type physical destinations, NULL-type materialization for barcoded bottles, materialization of populated bottles at multi-type destinations, stable annual re-import, discarded dates, placement-only records, missing storage barcode and user aliases.
2. Add lifecycle tests for checkout concurrency, staged barcode completion, accepted and rejected physical moves, NULL-type assignment at one-type destinations, ambiguity rejection at multi-type destinations, checkout to `USER`, explicit classification edits, quantity changes and discard retention.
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
- `GET /api/locations` and `GET /api/sub-locations`; support a bottle-aware compatibility filter for destination pickers.
- `GET /api/location-types`.
- `GET /api/users` (inventory administrators only).
- `POST /api/search/structure`.
- `POST /api/imports/inventory/validate` and `/api/imports/inventory/commit`.
- `POST /api/imports/chemistry/validate` and `/api/imports/chemistry/commit`.

All list routes are paged, all mutation routes are authenticated, and mutating inventory/import operations require an administrator role. Bottle placement mutations return an explicit validation error for an incompatible physical destination; clients must not convert that error into a successful-looking move.

## 7. Remaining product decisions

Phase 0 items 1-8 are resolved as documented above.

1. Decide the review/UI workflow for the 382 live NULL-type bottles; show them as `UNCLASSIFIED` and allow explicit classification or assignment through a later single-type move. The 86 barcode-less source rows remain staged.
2. Decide whether authoritative user identity will later come from a directory service rather than `CIMS_users.txt` plus reviewed CSV candidates.
3. Review and later classify the 382 materialized NULL-type bottles. A barcode completion operation creates or updates the live bottle rather than relying on a placeholder primary key.

## 8. Recommended first milestone

Start with the location/sub-location model and the 23,054-row CSV importer, not the structure editor. The first acceptance criterion is that every CSV row is staged and classified and all 247 source discard dates remain auditable. All 22,791 barcoded source rows materialize. Their populated `Egenskap` values remain per-bottle types, 308 safe inferences are recorded (281 materialized and 27 staged because of missing barcodes), and 382 materialized bottles retain NULL type until a qualifying later move or explicit classification. All 86 barcode-less bottle rows remain staged, including 40 of the 422 originally blank rows. The result is 22,791 live bottles and 86 staged bottle rows, with no silent classification of an unresolved bottle.
