# CIMS – implementation plan and data model

## 1. What the KLARA sample tells us

The supplied workbook `KLARA_sample.xlsx` contains one sheet (`Sheet1`), 22 columns, one header row and 29 bottle rows. It is a useful schema sample, but it is not the complete 23,000-bottle export, so the complete workbook still needs a profiling/dry-run before production import.

The most important observed facts are:

- `KLARA id` is repeated when there are multiple physical bottles for the same reagent. In this sample there are 29 rows, 24 distinct KLARA IDs and 24 distinct product names. Three KLARA IDs have multiple bottles (one has four bottles; two have two each).
- `Streckkod` is bottle-level data: the sample has 28 non-empty, distinct barcodes and one row without a barcode. Values include both numeric-looking strings and alphanumeric values such as `B14144`; store them as text, never as integers.
- The rows grouped by `KLARA id` agree on `Produkt`, `CAS`, and `Smiles` in this sample. That supports using KLARA ID as the external key for the reagent master record, while keeping each spreadsheet row as a separate bottle.
- Chemical master fields are `Produkt`, `CAS`, `EG-nummer`, `Molekylvikt`, `KLARA id`, and `Smiles`.
- Bottle fields include `Streckkod`, `Typ`, `Mängd`, `Enhet`, `Kommentar`, `Beställare`, `Bäst före`, `Batch`, `Artikel`, `Kvalitet`, and `Koncentration`.
- Location is represented as four levels/labels: `Byggnad`, `Våning`, `Rum`, and `Lagring`. `Avdelning` is a separate organizational field.
- Amounts include fractional values (for example 0.5) and at least `g` and `mg`, so use a decimal numeric type plus a separate unit field.
- SMILES values include stereochemistry and salts. At least one value also has a `|...|` extension (`|&1:2,8,r|`), so test the chosen parser against CXSMILES-style annotations. Preserve the imported string exactly; create canonical/isomeric representations separately rather than overwriting the source value.
- In this sample, CAS is absent for one row, SMILES for four, molecular weight for three, and barcode for one. `Beställare`, `Batch`, `Artikel`, `Kvalitet`, and `Koncentration` are empty in all 29 sample rows. `Bäst före` contains the text `0` in some rows and is otherwise empty; do not interpret `0` as a date without confirming KLARA's convention.
- `Typ` is `Inventering` in all populated sample rows. Keep this as imported source metadata; do not assume it is the live bottle status.

## 2. Core modelling decision

Use two distinct entities:

1. **Reagent** – the KLARA/catalogue-level record describing what the material is. One reagent may have several bottles. `KLARA id` maps here.
2. **Bottle** – one physical container. Each input spreadsheet row represents one bottle. `Streckkod` maps here when present.

This supports the required workflows cleanly: search for a reagent, see all its bottles, check out one specific bottle, return it, move it, or discard it without deleting its record.

Do not merge reagent records using name or CAS alone. The safest initial match key is the KLARA ID. Rows without a KLARA ID, or rows whose records conflict on name/CAS/SMILES, should be flagged for review rather than silently merged.

## 3. Proposed MySQL tables

The companion file `CIMS_schema.sql` contains starter DDL for these tables:

| Table | Purpose |
|---|---|
| `reagents` | One row per KLARA reagent/catalogue entry; name, CAS, EC number, molecular weight and external KLARA ID. |
| `reagent_structures` | Original imported SMILES plus parsed/canonical SMILES, InChI/InChIKey, fingerprint and parse status. A reagent can exist without a structure. |
| `bottles` | One row per physical bottle, including barcode, amount/unit, batch/article/quality/concentration, expiry source value, location, department and current status. |
| `storage_locations` | Normalized building/floor/room/storage combination. |
| `departments` | Normalized `Avdelning` values. |
| `users` | CIMS users, keyed by an internal ID and optionally linked to the external user code (for example `r1699`). |
| `bottle_events` | Append-only audit history for registration, checkout, check-in, discard, restore, move and quantity adjustment. |
| `import_batches` | One record per imported workbook, including file hash, status and row counts. |
| `import_staging_rows` | Raw row JSON plus validation result and links to the created/updated reagent and bottle. |

### Bottle status and audit rules

- `bottles.status` is the current state (`AVAILABLE`, `CHECKED_OUT`, `DISCARDED`, or `MISSING`).
- Checkout stores the current borrower and checkout timestamp on the bottle for fast list views. Every change is also written to `bottle_events` in the same database transaction.
- Check-in clears the current borrower fields and records a check-in event.
- Discard changes status to `DISCARDED`; it does not delete the bottle or its event history.
- The application should prevent checkout of discarded/missing bottles and prevent more than one active checkout for a bottle. Enforce this in a transactional service operation (lock the bottle row with `SELECT ... FOR UPDATE`).
- Do not expose physical DELETE for reagents, bottles, users, locations or event history in the normal application UI. Use inactive/archived flags where needed.

### Structure search

MySQL stores the structure data, but it is not itself a chemistry-aware substructure-search engine. Use RDKit (or another selected cheminformatics library) in the Flask service to parse and standardize SMILES, calculate InChIKey and generate fingerprints. For a collection of this size, a first implementation can use fingerprints to shortlist candidates and then run exact substructure/similarity checks in Python. Keep this behind a structure-search service so the search engine can change later.

Preserve `Smiles` from KLARA as `source_smiles`. A failed parse must not reject the bottle import; record the parse status/error and allow the inventory record to be managed without structure search until corrected.

## 4. Implementation phases

### Phase 0 – confirm the full export contract

1. Profile the complete 23,000-row workbook: sheet names, row count, blank rates, data types, distinct values, barcode duplicates, missing KLARA IDs, repeated KLARA IDs, and conflicting reagent metadata within one KLARA ID.
2. Confirm KLARA's meaning of `Bäst före = 0`, `Typ`, and whether a blank barcode can be assigned later.
3. Confirm whether each row is always one physical bottle and whether `Streckkod` is unique across all 23,000 rows.
4. Review the user file. Import only well-formed user-code/name pairs automatically; keep unstructured lines for manual reconciliation.

**Deliverable:** signed-off column mapping and a data-quality report, before production data is loaded.

### Phase 1 – database and backend foundation

1. Create the `CIMS` MySQL database using InnoDB and `utf8mb4`.
2. Add SQLAlchemy models and Alembic/Flask-Migrate migrations for the schema.
3. Implement a service layer for reagent, bottle, user and location operations; keep route handlers thin.
4. Add request validation, structured logging, configuration via environment variables, and database transactions.
5. Add authentication/authorization. At minimum distinguish normal users from inventory administrators who can register, discard, restore and adjust quantities.

**Deliverable:** Flask health endpoint, database migrations, and basic authenticated API.

### Phase 2 – robust KLARA importer

1. Build a command-line import tool using a read-only Excel reader.
2. Load each row into `import_staging_rows` as raw JSON before transforming it.
3. Implement a dry-run that reports counts and issues without modifying production reagent/bottle records.
4. Group reagent records by `KLARA id`; validate that name, CAS, EC number, molecular weight and SMILES are consistent within each group.
5. Create one bottle per spreadsheet row. Map barcode to `bottles.barcode`; preserve blank barcodes as NULL and flag them for review.
6. Normalize locations and departments while retaining exact source values.
7. Convert valid expiry values to `expiry_date` only after the KLARA convention is confirmed; preserve the raw value regardless.
8. Make re-import safe: identify the same exact workbook by SHA-256; use barcode as the bottle match key where available. Rows without a barcode need explicit reconciliation or a stable upstream row identifier before repeated exports can be merged safely.
9. Commit only after validation and show a summary: reagent count, bottle count, inserted/updated/skipped rows, and warnings/errors.

**Deliverable:** repeatable dry-run and import, with an auditable import report.

### Phase 3 – basic inventory UI

1. React + TypeScript application shell and login.
2. Reagent search/list view with name, CAS, KLARA ID, structure thumbnail and bottle counts.
3. Reagent detail page showing every bottle and its barcode, quantity/unit, location, department, status, expiry, batch and comments.
4. Bottle detail page with event history.
5. Filters for location, department, status, quantity unit and expiry.

**Deliverable:** users can find a reagent and identify the physical bottle they need.

### Phase 4 – inventory operations

1. Register a new reagent and one or more bottles.
2. Add a bottle to an existing reagent.
3. Check out a specific bottle to a registered user.
4. Check a bottle back into the store and record its return location.
5. Move a bottle between storage locations.
6. Discard a bottle with a mandatory reason; preserve its database record and history.
7. Add quantity adjustment with reason and event record if partial consumption is to be tracked.

**Deliverable:** complete bottle lifecycle with audit history and transactional consistency.

### Phase 5 – chemical structure editor and structure search

1. Add a structure editor to reagent create/edit screens.
2. Validate structures server-side and store both the exact entered string and standardized representations.
3. Implement exact identity lookup (InChIKey/canonical SMILES), substructure search and similarity search.
4. Add structure thumbnails generated from the stored structure.
5. Make invalid/missing structures visible as data-quality states rather than blocking non-chemical inventory records.

**Deliverable:** structure-based discovery and structure entry.

### Phase 6 – hardening and rollout

1. Add automated tests for importing, duplicate detection, barcode uniqueness, status transitions, checkout concurrency and discard retention.
2. Test the importer on the full export in a staging database and reconcile all warnings.
3. Add database backups, restore test, monitoring and operational logging.
4. Run user acceptance testing with a small group before opening the application to everyone.

**Deliverable:** production-ready CIMS with verified import and recovery process.

## 5. Suggested API surface

- `GET /api/reagents` – filter and page reagent records.
- `GET /api/reagents/{id}` – reagent detail plus bottle summary.
- `GET /api/reagents/{id}/bottles` – all physical bottles for a reagent.
- `POST /api/reagents` – create reagent and initial structure.
- `POST /api/reagents/{id}/bottles` – register another bottle.
- `POST /api/bottles/{id}/checkout` – checkout to a user.
- `POST /api/bottles/{id}/checkin` – check in and optionally set return location.
- `POST /api/bottles/{id}/discard` – discard with reason.
- `POST /api/bottles/{id}/move` – change location.
- `GET /api/bottles/{id}/events` – audit history.
- `POST /api/search/structure` – exact, substructure or similarity search.
- `POST /api/imports/klara/validate` and `POST /api/imports/klara/commit` – staged import workflow.

Use pagination for list endpoints and return bottle-level status in reagent summaries.

## 6. Important decisions still to confirm

1. Does `Bäst före = 0` mean “no expiry date”, “not specified”, or something else?
2. Is every non-empty barcode globally unique in the full export? What should happen to the rows without barcodes?
3. Is `Mängd` the original package quantity, the current remaining quantity, or a mixture depending on `Typ`?
4. Is `Typ` merely a KLARA record category (for example `Inventering`), or does it encode availability/status?
5. Should check-out be allowed for every bottle type, or only bottles with a barcode?
6. Does the organization have an authoritative user directory for the codes in `CIMS_users.txt`?

## 7. Recommended first development milestone

Do not start with the structure editor. Start with **Phase 0 plus the importer and reagent/bottle schema**. Once all 23,000 rows can be imported, reconciled and browsed reliably, the structure editor and checkout workflows can be added against a stable data model.
