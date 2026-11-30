# CIMS – implementation plan and data model

Backend: Python Flask + local MySQL (database `CIMS`). Frontend: React. The companion file `CIMS_schema.sql` contains the DDL.

## 1. What the KLARA export tells us

The workbook `import/KLARA_2026-11-24_1023.xlsx` is the current full inventory export from the old system: one sheet (`Sheet1`), 22 columns, one header row and **22,765 data rows** (profiled 2026-11-30 with openpyxl; script `import/dup_barcodes.py` is kept for re-verification).

Columns: `Produkt`, `CAS`, `EG-nummer`, `Streckkod`, `Molekylvikt`, `Typ`, `Mängd`, `Enhet`, `Byggnad`, `Våning`, `Rum`, `Lagring`, `Avdelning`, `Kommentar`, `Beställare`, `Bäst före`, `Batch`, `Artikel`, `Kvalitet`, `Koncentration`, `KLARA id`, `Smiles`.

Observed facts:

- **Compounds.** `KLARA id` is present and purely numeric on every row; there are 14,384 distinct values, so the export covers 14,384 compounds. 4,581 compounds have more than one row (bottle). Within one KLARA id the values of `Produkt`, `CAS` and `Smiles` never conflict (0 inconsistent groups), so the KLARA id is a safe compound key.
- **Bottles.** 22,531 rows carry a `Streckkod`; every one of them is `Typ='Inventering'` (19,608) or `Typ='Inköp'` (2,923). Barcodes are numeric-looking strings and `B`-prefixed alphanumerics such as `B14144` — store as text. There are **7 barcodes that each occur twice**, always as two adjacent rows that are duplicates of each other (6 pairs are n-Butyllithium 2.5 M, KLARA 19256, where the second row additionally lacks `Molekylvikt`/`Smiles`; one pair, `B53616`, is fully identical). These are old-system double entries; the owner is verifying them. The import keeps one bottle per barcode.
- **Rows without a barcode (234).** 86 are `Typ='Inventering'` with quantity and location — real bottles that simply have no label yet. 50 are `Typ='Max lagrad mängd'` (max stored amount per compound, e.g. Aceton 10 liter) — policy notes, not bottles. 98 have no `Typ` and no `Mängd` at all — compound-level records (16 of them also carry the artifact value `Byggnad='Byggnad'`).
- **Location.** `Byggnad` is nearly constant (`95:71 Scilifelab Alpha`; 22 rows hold the literal header text `Byggnad`). `Våning` has two meaningful values: `Alfa 5` (22,138 rows) and `Users CIMS` (605 rows). `Rum` has 35 distinct values: about 18 room/place labels (`a5400-Org`, `a5250-Fridge`, `A5300`, `A5690 CBCS Biochemistry lab`, `On top of locker chem store`, …) and 15 person names (`Henriksson, Martin` — 130 rows, `Haraldsson, Martin` — 91, …). **545 rows** name a person that maps to a code in `CIMS_users.txt`; all of them have `Våning='Users CIMS'` and no `Lagring`. 26 person rows do not map: `Klingegård, Fredrik` (25 rows — in the users file but without a code) and `Ranty, Emma` (1 row — not in the users file). The remaining 34 `Users CIMS` rows are the room label `On top of locker chem store`.
- `Lagring` is the shelf/box position inside the room (1,650 distinct values such as `L04/64c`, `Chemistry fridge 1/Box F2`); empty for person-location rows.
- **Quantities.** `Mängd` is numeric wherever present (21,235 rows). Units seen: `g` 17,106; `ml` 2,117; `mg` 1,666; `kg` 162; `liter` 160; `ul` 10; `units` 7; `Kit` 5; `ug` 2; missing 1,530.
- **Expiry.** `Bäst före` contains a single value, `0` (4,471 rows); everything else is empty. Working assumption: `0` = "no expiry specified", so the raw value is kept and `expiry_date` stays NULL.
- **Data quality.** `CAS` missing 399 rows, plus 5 nonstandard values (`n.a.`, `N.A.`, `n/a`, `N/A`, `90914-08-02`). `Smiles` missing 1,792 rows; `Molekylvikt` missing 1,808; `EG-nummer` missing 10,321. `Batch`, `Artikel`, `Kvalitet`, `Koncentration` are empty in **all** 22,765 rows. `Beställare` holds 7 initial-like values (`mh`, `tk`). `Avdelning` is a single value on every row: `A5- CBCS-Annika Jensen (MBB-KI)`.
- **SMILES values** include stereochemistry and salts; at least one carries a `|...|` extension (`|&1:2,8,r|`), so the parser choice must be tested against CXSMILES-style annotations. Preserve the imported string exactly; create canonical/isomeric representations separately.

### The user file

`import/CIMS_users.txt` contains 24 well-formed `code Name` lines (first column codes like `r1699`, second column display names like `Wallner, Olle`), one name without a code (`Klingegård, Fredrik`), and one unstructured line (`SL31894  rummet`). Only the well-formed pairs are imported automatically; the other lines are kept for manual reconciliation. Note that in the Excel export, people appear in `Rum` **by display name**, not by code — the importer must match on the name and then store the code.

## 2. Core modelling decision

Two distinct entities:

1. **Compound** (table `compound`) – the catalogue-level record describing what the material is; one compound can have many bottles. The old `KLARA id` value is carried over unchanged as the compound's own primary key **`cims_id`** (CIMS_ID). Newly registered compounds continue the auto-increment sequence above the highest imported value.
2. **Bottle** (table `bottles`) – one physical container. The old `Streckkod` barcode is the bottle's own primary key **`bottle_id`**. Every barcoded export row is one bottle; the 86 label-less `Inventering` rows become bottles with generated placeholder ids (`TMP-#####`, `is_placeholder_id = 1`) until a real label is printed (the PK is then updated; all foreign keys follow via `ON UPDATE CASCADE`).

Do not merge compound records using name or CAS alone; the carried-over KLARA id is the match key. Rows whose records conflict on name/CAS/SMILES within one KLARA id should be flagged for review (no conflicts exist in the current export).

**Users can be locations.** The `locations` table holds both room locations (label = the old `Rum` room label) and user locations (label = the user code, linked to `users`). A bottle always has its current location; "checked out to a user" simply means its location is a USER location. This matches the requirement that on import the first column of `CIMS_users.txt` (e.g. `r1699`) is used as the location when `Rum` holds a person's name.

**Rows that are not bottles.** `Typ='Max lagrad mängd'` (50 rows) fills `compound.max_stored_quantity_value/unit`. Rows without `Typ` (98 rows, none with a quantity) create/update the compound only. All raw row data is preserved in `import_staging_rows.raw_row` regardless.

## 3. Proposed MySQL tables

| Table | Purpose |
|---|---|
| `compound` | One row per KLARA catalogue entry, keyed by carried-over `cims_id`; name, CAS, EC number, molecular weight, max stored quantity. |
| `compound_structures` | Original imported SMILES plus parsed/canonical SMILES, InChI/InChIKey, fingerprint and parse status, one row per compound. |
| `bottles` | One row per physical bottle, keyed by `bottle_id` (the barcode); quantity/unit, shelf label, comment, expiry raw/date, location, department, status, placeholder flag. |
| `locations` | Normalized storage places; `kind='ROOM'` (room label) or `kind='USER'` (user code, linked to `users`). |
| `departments` | Normalized `Avdelning` values (single value in the current export). |
| `users` | CIMS users keyed by the user code from `CIMS_users.txt` (`r1699`), plus display name. |
| `bottle_events` | Append-only audit history: registration, checkout, check-in, discard, restore, move, quantity adjustment, comment. |
| `import_batches` | One record per imported workbook: file hash, status, row counts, summary JSON. |
| `import_staging_rows` | Raw row JSON plus validation result and links to the created compound and bottle. |

### Column mapping (Excel → CIMS)

| Excel column | CIMS target | Notes |
|---|---|---|
| `Produkt` | `compound.name` | |
| `KLARA id` | `compound.cims_id` | primary key, value carried over |
| `CAS` | `compound.cas_number` | `n.a.`/`N.A.`/`n/a`/`N/A` → NULL + warning; `90914-08-02` → warning |
| `EG-nummer` | `compound.ec_number` | |
| `Molekylvikt` | `compound.molecular_weight` | |
| `Smiles` | `compound_structures.source_smiles` | preserved verbatim |
| `Streckkod` | `bottles.bottle_id` | primary key; missing → `TMP-#####` placeholder |
| `Typ` | `bottles.source_record_type` | `Inventering`/`Inköp` → bottle; `Max lagrad mängd` → compound note; empty → compound only |
| `Mängd` / `Enhet` | `bottles.quantity_value` / `quantity_unit` | |
| `Lagring` | `bottles.shelf_label` | |
| `Rum` | `locations` | room label, or person name → user code via `CIMS_users.txt` → USER location |
| `Byggnad` / `Våning` | staging `raw_row` only | nearly constant; literal `Byggnad` = artifact → NULL |
| `Avdelning` | `departments` | |
| `Kommentar` | `bottles.comment_text` | |
| `Bäst före` | `bottles.expiry_raw` | only value seen: `0` → `expiry_date` stays NULL (assumption) |
| `Beställare`, `Batch`, `Artikel`, `Kvalitet`, `Koncentration` | staging `raw_row` only | empty or near-empty in the current export |

### Bottle status and audit rules

- `bottles.status` is the current state: `AVAILABLE` (location is a ROOM), `CHECKED_OUT` (location is a USER), `DISCARDED`, or `MISSING`. The service layer keeps status consistent with the location kind; `DISCARDED`/`MISSING` bottles keep their last location for history.
- **Checkout** = move the bottle to a user's location and set `CHECKED_OUT`; **check-in** = move it to a room location and set `AVAILABLE`. Both write a `bottle_events` row in the same transaction and lock the bottle row first (`SELECT ... FOR UPDATE`).
- Discard sets `DISCARDED` with a mandatory reason; it never deletes the bottle or its event history. Restore moves it back to `AVAILABLE` (or `CHECKED_OUT`) with an event.
- The service prevents checkout of `DISCARDED`/`MISSING` bottles. Bottles with placeholder ids have no scannable barcode; they can still be found by name search and checked out.
- Do not expose physical DELETE for compounds, bottles, users, locations or event history in the normal UI. Use `is_active` flags where needed.

### Structure search

MySQL stores the structure data but is not a chemistry-aware substructure engine. Use RDKit (or another selected cheminformatics library) in the Flask service to parse and standardize SMILES, calculate InChIKey and generate fingerprints. For ~14,400 compounds, a first implementation can use fingerprints to shortlist candidates and then run exact substructure/similarity checks in Python. Keep this behind a structure-search service so the engine can change later.

Preserve `Smiles` from KLARA as `source_smiles`. A failed parse must not reject the import; record the parse status/error and let the record be managed without structure search until corrected.

## 4. Implementation phases

### Phase 0 – confirm the export contract (mostly done)

Completed by the 2026-11-30 profiling above. Remaining confirmations:

1. **Duplicate barcodes** — the owner is checking the 7 pairs (Excel rows 387/388, 433/434, 435/436, 988/989, 2165/2166, 3336/3337, 22064/22065; list produced by `import/dup_barcodes.py`). Expected outcome: old-system double entries, import one bottle per barcode.
2. **Unmapped persons** — assign a user code for `Klingegård, Fredrik` (25 rows) or decide the bottles go to an unknown location; add `Ranty, Emma` (1 row) to the user file or leave it unmapped.
3. **`Bäst före = 0`** — confirm it means "no expiry specified" (safe assumption: it is the only value present).
4. **CIMS_ID** — confirm the interpretation that `cims_id` is seeded with the old `KLARA id` value and new compounds are auto-numbered above it.

**Deliverable:** the four confirmations above, then the importer is unblocked.

### Phase 1 – database and backend foundation

1. Create the `CIMS` MySQL database using InnoDB and `utf8mb4` (`CIMS_schema.sql`).
2. Add SQLAlchemy models and Alembic/Flask-Migrate migrations for the schema.
3. Seed `users` from `CIMS_users.txt` (the 24 well-formed `code Name` lines) and `departments`/`locations` as the import progresses.
4. Implement a service layer for compound, bottle, user and location operations; keep route handlers thin.
5. Add request validation, structured logging, configuration via environment variables, and database transactions.
6. Add authentication/authorization. At minimum distinguish normal users from inventory administrators who can register, discard, restore and adjust quantities.

**Deliverable:** Flask health endpoint, database migrations, and basic authenticated API.

### Phase 2 – KLARA importer

1. Command-line import tool using a read-only Excel reader.
2. Load each row into `import_staging_rows` as raw JSON before transforming it.
3. Dry-run that reports counts and issues without touching production records.
4. Group compound records by `KLARA id` (→ `cims_id`); validate consistency within each group (currently 0 conflicts).
5. Create one bottle per barcoded row with `bottle_id = Streckkod`; for the 7 duplicated barcodes keep the more complete row and mark the other staging row `SKIPPED` (pending confirmation).
6. Give the 86 label-less `Inventering` rows `TMP-#####` ids with `is_placeholder_id = 1`.
7. `Max lagrad mängd` rows → `compound.max_stored_quantity_*`; no-`Typ` rows → compound only.
8. Resolve `Rum` to a location: room label as-is, person name via display-name match in `CIMS_users.txt` → USER location with the code as label; unmapped names → `location_id NULL` + warning.
9. `Bäst före` → `expiry_raw` only; `expiry_date` stays NULL until the convention is confirmed. `CAS` placeholders (`n.a.` etc.) → NULL + warning.
10. Re-import safety: identify the same workbook by SHA-256; `bottle_id` (now unique) and `cims_id` are stable match keys. A `KLARA id` reappearing in a later export under a value already taken by a *different* compound must be flagged, not merged.
11. Commit only after validation, with a summary: compounds, bottles, placeholder ids, skipped duplicates, warnings/errors.

**Deliverable:** repeatable dry-run and import, with an auditable import report.

### Phase 3 – basic inventory UI

1. React + TypeScript application shell and login.
2. Compound search/list view with name, CAS, CIMS ID, structure thumbnail and bottle counts.
3. Compound detail page showing every bottle: `bottle_id`, quantity/unit, location (room or user), shelf label, status, expiry, comments.
4. "List all bottles" view with filters for location (room/user), department, status, quantity unit and expiry.
5. Bottle detail page with event history.

**Deliverable:** users can find a compound and identify the physical bottle they need.

### Phase 4 – inventory operations

1. Register a new compound and one or more bottles (new compounds get an auto-generated `cims_id`; new bottles get their `bottle_id` from a scanned/entered barcode, or a placeholder when label-less).
2. Add a bottle to an existing compound.
3. Check out a specific bottle to a registered user (move to the user's location).
4. Check a bottle back in to a location (move to a room location).
5. Move a bottle between storage locations.
6. Assign a real barcode to a placeholder bottle (PK update, cascades to events).
7. Discard a bottle with a mandatory reason; preserve its record and history.
8. Quantity adjustment with reason and event record if partial consumption is to be tracked.

**Deliverable:** complete bottle lifecycle with audit history and transactional consistency.

### Phase 5 – chemical structure editor and structure search

1. Add a structure editor to compound create/edit screens.
2. Validate structures server-side and store both the exact entered string and standardized representations.
3. Implement exact identity lookup (InChIKey/canonical SMILES), substructure search and similarity search.
4. Add structure thumbnails generated from the stored structure.
5. Make invalid/missing structures visible as data-quality states rather than blocking non-chemical inventory records.

**Deliverable:** structure-based discovery and structure entry.

### Phase 6 – hardening and rollout

1. Automated tests for importing, duplicate-barcode handling, placeholder-id replacement, status transitions, checkout concurrency and discard retention.
2. Run the importer on the full export in a staging database and reconcile all warnings (expected: 7 skipped duplicate rows, 26 unmapped-person rows, ~6 CAS warnings, 86 placeholder bottles).
3. Database backups, restore test, monitoring and operational logging.
4. User acceptance testing with a small group before opening the application to everyone.

**Deliverable:** production-ready CIMS with verified import and recovery process.

## 5. Suggested API surface

- `GET /api/compounds` – filter and page compound records.
- `GET /api/compounds/{cims_id}` – compound detail plus bottle summary.
- `GET /api/compounds/{cims_id}/bottles` – all physical bottles for a compound.
- `POST /api/compounds` – create compound and initial structure.
- `POST /api/compounds/{cims_id}/bottles` – register another bottle.
- `GET /api/bottles` – list all bottles with filters (location, status, department, expiry, placeholder).
- `GET /api/bottles/{bottle_id}` – bottle detail.
- `POST /api/bottles/{bottle_id}/checkout` – check out to a user (user code).
- `POST /api/bottles/{bottle_id}/checkin` – check in to a location (room or user).
- `POST /api/bottles/{bottle_id}/discard` – discard with reason.
- `POST /api/bottles/{bottle_id}/move` – change location.
- `POST /api/bottles/{bottle_id}/barcode` – replace a placeholder id with a real barcode.
- `GET /api/bottles/{bottle_id}/events` – audit history.
- `GET /api/locations` – all locations (rooms + users) for pickers/filters.
- `POST /api/search/structure` – exact, substructure or similarity search.
- `POST /api/imports/klara/validate` and `POST /api/imports/klara/commit` – staged import workflow.

Use pagination for list endpoints and return bottle-level status in compound summaries.

## 6. Important decisions still to confirm

1. The 7 duplicated barcodes: confirmed as old-system double entries (one bottle each), or are any of them two real bottles sharing a label? (Rows listed in Phase 0.)
2. `Klingegård, Fredrik` (25 rows) and `Ranty, Emma` (1 row): which user code/location do their bottles go to?
3. Does `Bäst före = 0` mean "no expiry date" / "not specified"? (Assumed yes — it is the only value in the export.)
4. CIMS_ID: confirm that it is seeded with the old `KLARA id` value and new compounds are auto-numbered above it.
5. Location model: the plan proceeds with a single `locations` table where users are locations (checkout = move to a user location). Say the word if a separate `checked_out_to_user` field is preferred instead.
6. Does the organization have an authoritative user directory beyond `CIMS_users.txt`?

## 7. Recommended first development milestone

Do not start with the structure editor. Start with **Phase 0 confirmations plus the importer and the compound/bottle schema**. Once all 22,765 rows can be imported, reconciled and browsed reliably, the structure editor and checkout workflows can be added against a stable data model.