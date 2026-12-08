from __future__ import annotations

import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv


def main() -> None:
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    uvicorn.run(
        "backend.api.app:app",
        host=os.environ.get("CIMS_API_HOST", "127.0.0.1"),
        port=int(os.environ.get("CIMS_API_PORT", "8000")),
        reload=os.environ.get("CIMS_API_RELOAD", "0") == "1",
    )


if __name__ == "__main__":
    main()
