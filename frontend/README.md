# CIMS React desktop UI

The Phase 3 desktop interface uses React, TypeScript and Vite.

```bash
npm install
npm run dev
```

The API URL defaults to `http://127.0.0.1:8000/api`. Override it with
`VITE_API_BASE_URL` when needed. Start the backend with `cims-api`; local
username/password settings come from the repository-root `.env`.

Ketcher 3.21 powers the `/structure-editor` page. Use Node 24.20 or newer
when installing and building the frontend. The Ketcher UI and Indigo WASM
worker are loaded only when the structure editor page is opened; no separate
chemistry service is required.

```bash
npm test
npm run lint
npm run build
```
