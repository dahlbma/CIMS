# CIMS backend tooling

The first backend slice is the inventory CLI importer. It validates the current
48-column Windows-1252 CSV, stages every row, and can materialize the inventory
in one MySQL transaction.

## Setup

```bash
python -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
mysql -h localhost -u cims_user -p CIMS < design/CIMS_schema.sql
read -rsp 'CIMS DB password: ' CIMS_DB_PASSWORD
export CIMS_DB_PASSWORD
```

The default database connection is `cims_user@localhost:3306/CIMS`, matching
the local development setup. Override individual settings with
`CIMS_DB_HOST`, `CIMS_DB_USER`, `CIMS_DB_PORT`, and `CIMS_DB_NAME`, or provide
a complete `CIMS_DATABASE_URL` at runtime.

## Validate

```bash
.venv/bin/cims-import validate
```

The command reports row, bottle, warning, new-user, alias, and classification
counts without connecting to MySQL. Validation accepts the exact 48-header
contract and preserves all source values in the staging payload.

## Dry run and commit

```bash
.venv/bin/cims-import import
.venv/bin/cims-import import --commit
```

Database writes are disabled unless `--commit` is supplied. A commit is one
transaction; a failed statement rolls back the whole batch. Exact-file
re-imports are rejected by SHA-256.

Add `--json` for machine-readable output or `--report path/to/report.json` to
persist the summary:

```bash
.venv/bin/cims-import validate --json --report import-report.json
```

## Tests

```bash
.venv/bin/pytest -q
```
