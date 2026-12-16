# CIMS backend tooling

The first backend slice is the inventory CLI importer. It validates the current
48-column Windows-1252 CSV, stages every row, and can materialize the inventory
in one MySQL transaction.

## Setup

```bash
python -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
# Apply once with an account permitted to create triggers:
mysql --login-path=cims-admin CIMS < design/CIMS_schema.sql
```

The default database connection is `cims_user@localhost:3306/CIMS`, matching
the local development setup. Override individual settings with
`CIMS_DB_HOST`, `CIMS_DB_USER`, `CIMS_DB_PORT`, and `CIMS_DB_NAME`, or provide
a complete `CIMS_DATABASE_URL` at runtime. To reuse an encrypted MySQL client
profile without a password prompt, set `CIMS_MYSQL_LOGIN_PATH=cims` or pass
`--mysql-login-path=cims` to an import command.

With binary logging enabled, a database administrator must apply the schema
triggers once. `cims_user` only needs `CIMS`-scoped privileges for normal
imports and queries. The trigger installer needs permission to create triggers
(normally `TRIGGER` on `CIMS` plus `SUPER` while
`log_bin_trust_function_creators=0`); migrations create each trigger with
`cims_user@localhost` as its definer, so that account must retain
`ALL PRIVILEGES ON CIMS.*`.

Application moves use `backend.inventory.move_bottle`. If an imported bottle
has NULL `location_type`, moving it to a physical destination that accepts
exactly one type assigns that value in the same transaction and audit event.
Moving it to a multi-type destination requires an explicit valid type.

## Validate

```bash
.venv/bin/cims-import validate
```

Chemistry supplementation is imported separately from the historical
workbook and never creates inventory bottles:

```bash
.venv/bin/cims-chemistry-import validate
.venv/bin/cims-chemistry-import import --commit --mysql-login-path=cims
```

The chemistry importer stores the exact workbook SMILES, canonical RDKit
SMILES, InChI, InChIKey, Morgan fingerprint, RDKit-calculated molecular
formula and monoisotopic mass, molecular weight and EC number. Invalid source
structures and rows without SMILES remain visible as `INVALID`/`UNSUPPORTED`;
they do not block valid structures.

The command reports row, bottle, warning, new-user, alias, and classification
counts without connecting to MySQL. Validation accepts the exact 48-header
contract and preserves all source values in the staging payload. During
reconciliation, a blank bottle classification is inherited only from its
unambiguous physical sub-location. Populated bottle types are preserved even
when one physical destination accepts multiple types. Barcoded bottles whose
type remains blank are materialized with NULL `location_type`; source rows
without `Barcode` remain staged until a real barcode is supplied. A source
`bastfore` of `0` means no expiry date. A populated `kasserad` marks the
linked bottle `DISCARDED`, using `Discarded` as the bottle date when available.

## Dry run and commit

```bash
.venv/bin/cims-import import
.venv/bin/cims-import import --commit
.venv/bin/cims-import import --commit --mysql-login-path=cims
```

Database writes are disabled unless `--commit` is supplied. A commit is one
transaction; a failed statement rolls back the whole batch. Exact-file
re-imports are rejected by SHA-256. The database schema also rejects any
classified physical bottle placement whose type is not accepted by its
destination. Imported unresolved bottles may retain NULL until a later
qualifying move assigns it.

## Reconcile only bottle locations

When the newer CBCS export primarily changes locations and adds bottles,
reconcile it without emptying CIMS or replaying all unchanged source rows:

```bash
.venv/bin/cims-location-reconcile \
  import/CBCS-YEARINVENTORY_2026-12-03-123400_2026.csv \
  import/CBCS-YEARINVENTORY_2026-12-16_2026.csv \
  --mysql-login-path=cims

.venv/bin/cims-location-reconcile \
  import/CBCS-YEARINVENTORY_2026-12-03-123400_2026.csv \
  import/CBCS-YEARINVENTORY_2026-12-16_2026.csv \
  --commit --mysql-login-path=cims
```

The command is a read-only dry run unless `--commit` is supplied. It verifies
that the previous CSV SHA-256 matches an `IMPORTED` batch, creates only missing
target storage locations, updates existing bottle locations, and imports only
source bottles absent from the previous snapshot in one transaction. Every
location update receives the normal `MOVED`, `CHECKED_IN`, or `CHECKED_OUT`
audit event. New bottles receive their normal `IMPORTED` audit event and a
17-row reconciliation import batch. It is safe to run again: bottles already at
the target or already imported are skipped.

Apply the current Alembic head before using this command on another database:

```bash
CIMS_MYSQL_LOGIN_PATH=cims-admin .venv/bin/alembic upgrade head
```

This command intentionally does not remove bottles missing from the current
source or update unrelated CSV metadata on existing bottles. The report lists
unreconciled removals so they can be handled separately.

## FastAPI foundation

Migrate an empty CIMS database with an appropriately privileged database user:

```bash
CIMS_MYSQL_LOGIN_PATH=cims-admin .venv/bin/alembic upgrade head
```

For the existing test database, record the already-applied baseline once:

```bash
CIMS_MYSQL_LOGIN_PATH=cims .venv/bin/alembic stamp head
CIMS_MYSQL_LOGIN_PATH=cims .venv/bin/alembic check
```

Configure at least one API bearer key through the environment. `CIMS_API_KEYS`
is either a JSON object keyed by token or an array of credential objects:

```bash
export CIMS_MYSQL_LOGIN_PATH=cims
export CIMS_API_KEYS='{"change-me":{"user_code":"r1699","role":"ADMIN"}}'
.venv/bin/cims-api
```

`READER` tokens can use catalog/list/detail routes. `ADMIN` tokens can also
use inventory mutation routes. `SUPERUSER` credentials additionally allow user
creation and activation/deactivation. Every administrator mutation locks and
revalidates the current bottle, placement and accepted location types in the
database before updating the audit event and inventory row.
Missing authentication configuration fails closed with HTTP 503; missing or
invalid bearer tokens return HTTP 401 and insufficient roles return HTTP 403.

For the Phase 3 browser login, configure a local username/password in the
ignored root `.env`:

```dotenv
CIMS_LOGIN_USER=change-me
CIMS_LOGIN_PASSWORD=change-me
CIMS_LOGIN_USER_CODE=cims
CIMS_LOGIN_ROLE=ADMIN
CIMS_SUPERUSER_USER=change-me
CIMS_SUPERUSER_PASSWORD=change-me
CIMS_SUPERUSER_USER_CODE=super
```

`cims-api` loads `.env` automatically. `POST /api/login` validates these local
credentials and returns a server-generated bearer token; the password is not
stored in the browser. The checked-in `.env.example` documents the variable
names without populated credentials.

Basic endpoints include:

- `GET /health` for unauthenticated process liveness.
- `GET /api/health` and `GET /api/me`.
- Compounds, bottles, bottle events, locations, sub-locations and location
  types. `GET /api/sub-locations?scanner_label=...` resolves either an
  actual sub-location barcode or the storage-ID fallback used for an
  unbarcoded storage row. Bottle responses include the compound
  `structure_status` used by the browser to avoid requesting unavailable
  structure thumbnails.
- Inventory registrations plus staged barcode-less bottle rows.
- Compound and bottle registration for administrators.
- Move, checkout, check-in, duplicate, discard/restore, quantity adjustment and explicit
  location-type operations for administrators.
- Creating a bottle from an existing bottle opens a prefilled review page;
  bottle-specific values are editable before the user selects the registrar
  and confirms the copy. The six-character `B#####` ID is generated by CIMS
  and displayed read-only. The server generates and rechecks the final ID
  during creation so clients cannot override it. The new bottle starts
  `CHECKED_OUT` at the selected registrar's personal CIMS user location and
  is moved from there by the normal check-in workflow.
- `GET /api/users` for administrators; `?include_inactive=true` is
  superuser-only.
- `POST /api/users` and `PATCH /api/users/{user_code}` for superuser-only
  user creation and activation/deactivation. Default user lists contain
  active users only, including inventory dropdown data. New active users
  receive a server-generated `r####` code and a personal `USER` sub-location
  under the CIMS user hub. Inactive r-codes remain reserved.
- `POST /api/staged-bottles/{id}/complete` materializes a source row only
  after a real barcode is supplied; `TMP-*` candidate IDs are never live
  bottle primary keys.
- `POST /api/compounds/{cims_id}/structure` parses and stores valid editor
  output for administrators, retaining source and canonical SMILES.
- `POST /api/compound-structures` registers a new catalogue compound and
  drawn structure atomically. Equivalent canonical structures are rejected
  with the existing CIMS ID instead of creating a duplicate. RDKit derives
  molecular formula, average molecular weight, monoisotopic mass, canonical
  SMILES, InChI, InChIKey and the search fingerprint automatically.
- Authenticated users can submit ZPL bottle and sub-location labels with
  `POST /api/bottles/{bottle_id}/label` and
  `POST /api/sub-locations/{sub_location_id}/label`. The CUPS queue and
  server are configured with `CIMS_LABEL_PRINTER` and `CIMS_CUPS_SERVER`.
  Barcode data uses a Code 128 Subset B start immediately followed by the
  normalized database barcode; the human-readable line is generated from the
  same value so, for example, `r1712` scans and prints as `r1712`.
- Scanner inputs accept legacy barcode labels wrapped as `+B...$`. The
  wrapper is removed before bottle or sub-location lookup; incomplete wrappers
  and ordinary barcode text are left unchanged.
- `users.display_name` is the canonical full name. `sub_locations.name` is a
  duplicated physical-location label and may contain an older spelling for a
  `USER` row; API responses and user-location labels use the linked user's
  `display_name` instead.
- `POST /api/search/structure` performs authenticated exact, substructure or
  thresholded Morgan/Tanimoto similarity search. The API performs RDKit
  fingerprint screening and graph verification; MySQL only stores the source
  structures and fingerprints.

## React inventory UI

```bash
cd frontend
npm install
npm run dev
```

Vite uses the dedicated fixed port `http://127.0.0.1:5175` and
`VITE_API_BASE_URL=http://127.0.0.1:8000/api`. The API's default CORS
configuration permits both `127.0.0.1:5175` and `localhost:5175`.
Vite will fail instead of silently selecting another port if 5175 is occupied.
It uses
`VITE_API_BASE_URL=http://127.0.0.1:8000/api` by default. Set that variable
when the API runs on another port.

The desktop UI provides compound and bottle search, detail pages, server-side
bottle filters, event history, expiry/source-registration context, and a data
quality dashboard. The all-bottles table includes each compound's structure
thumbnail while keeping the bottle ID as its single detail link. Discarding a
bottle requires both a note and an explicitly
selected active CIMS user, which is retained as the audit event actor. Compound
lists show molecular weight and support server-side MW sorting. Administrators
can register a new compound and chemical structure directly from the catalogue.
The **Check-in / Check-out** workspace is a focused two-scan workflow: scan a
box or user location and then scan a bottle, with compatibility enforced by
the server and distinct success/failure sounds. The selected location remains
active for multiple bottle scans. Scanning another location at any point
switches the active location immediately.
The bottle list supports server-side bottle-ID search without loading the full
register. Compound detail pages show
the source SMILES, canonical SMILES, InChIKey and a larger structure image.
Build and test commands are:

```bash
cd frontend
npm test
npm run lint
npm run build
```

All list endpoints are paged. Request logs are JSON and include a generated or
provided `X-Request-ID`, method, path, status and duration. Tokens are never
logged.

Add `--json` for machine-readable output or `--report path/to/report.json` to
persist the summary:

```bash
.venv/bin/cims-import validate --json --report import-report.json
```

## Tests

```bash
.venv/bin/pytest -q
```
