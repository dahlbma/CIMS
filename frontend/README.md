# CIMS React desktop UI

The desktop interface uses React, TypeScript and Vite for CIMS Phases 3 and 4.

```bash
npm install
npm run dev
```

The API URL defaults to `http://127.0.0.1:8000/api`. Override it with
`VITE_API_BASE_URL` when needed. Start the backend with `cims-api`; local
username/password settings come from the repository-root `.env`. The CIMS
frontend uses the fixed URL `http://127.0.0.1:5175`; it will report an error if
that port is already occupied instead of silently choosing another port.

Ketcher 3.18.0 powers the `/structure-editor` page. Use Node 24.20 or newer
when installing and building the frontend. The Ketcher UI and Indigo WASM
worker are loaded only when the structure search page is opened; no separate
chemistry service is required. Administrators can save valid drawings back to
the selected CIMS compound. The same page supports paged exact,
fingerprint-screened substructure and Morgan/Tanimoto similarity search against
the catalogue.

Administrators see an **Operations** workspace for registering a compound with
one or more bottles and completing staged barcode-less source rows. Compound
detail pages can add bottles to an existing registration. Bottle detail pages
provide compatible moves, checkout/check-in, quantity adjustment, explicit
location-type changes and discard/restore; every action records a mandatory
server-side audit event where required.

Administrators also have a **Check-in / Check-out** scanner workspace. It keeps
the barcode field focused through a two-scan cycle: scan a box or user
location, then scan a bottle to move it there. Successful and failed
transactions play distinct sounds. The selected box or user remains active so
multiple bottles can be processed. A new location barcode may be scanned at
any point to switch the active location; **Change location** clears the
selection.

The **Locations** page provides a searchable, collapsible location and
sub-location hierarchy. Bottles load on demand only when a sub-location is
expanded, with paginated links to each bottle and compound.

The **All bottles** table shows a compound structure thumbnail for every row.
The bottle ID is the single link to bottle details; the separate expiry and
redundant trailing action columns are omitted from that view.

The scanner workflow accepts both current barcodes and legacy labels wrapped
with `+B` and `$`. The extra characters are removed before bottle or location
lookup.

```bash
npm test
npm run lint
npm run build
```

## Production build behind a reverse-proxy sub-path

For serving under e.g. `https://host/CIMS/` (Apache `ProxyPass`), build
with a matching base path, router base and API prefix:

```bash
VITE_BASE_PATH=/CIMS VITE_API_BASE_URL=/CIMS/api npm run build -- --base=/CIMS/
```

`deploy/cims_web.py` strips the same prefix (`CIMS_WEB_STRIP_PREFIX=CIMS`,
the default) so direct access to the web port keeps working as well.
