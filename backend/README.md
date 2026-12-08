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
imports and queries.

Application moves use `backend.inventory.move_bottle`. If an imported bottle
has NULL `location_type`, moving it to a physical destination that accepts
exactly one type assigns that value in the same transaction and audit event.
Moving it to a multi-type destination requires an explicit valid type.

## Validate

```bash
.venv/bin/cims-import validate
```

The command reports row, bottle, warning, new-user, alias, and classification
counts without connecting to MySQL. Validation accepts the exact 48-header
contract and preserves all source values in the staging payload. During
reconciliation, a blank bottle classification is inherited only from its
unambiguous physical sub-location. Populated bottle types are preserved even
when one physical destination accepts multiple types. Barcoded bottles whose
type remains blank are materialized with NULL `location_type`; source rows
without `Barcode` remain staged until a real barcode is supplied.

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

Add `--json` for machine-readable output or `--report path/to/report.json` to
persist the summary:

```bash
.venv/bin/cims-import validate --json --report import-report.json
```

## Tests

```bash
.venv/bin/pytest -q
```
