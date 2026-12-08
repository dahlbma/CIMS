from __future__ import annotations

import os

import uvicorn


def main() -> None:
    uvicorn.run(
        "backend.api.app:app",
        host=os.environ.get("CIMS_API_HOST", "127.0.0.1"),
        port=int(os.environ.get("CIMS_API_PORT", "8000")),
        reload=os.environ.get("CIMS_API_RELOAD", "0") == "1",
    )


if __name__ == "__main__":
    main()
