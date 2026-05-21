from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PORT = 8000


def main() -> None:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    host = os.getenv("ARCHI_APP_HOST", "127.0.0.1")
    port = int(os.getenv("ARCHI_APP_PORT", str(DEFAULT_PORT)))
    reload_enabled = os.getenv("ARCHI_APP_RELOAD", "").lower() in {"1", "true", "yes"}
    uvicorn.run("app.main:app", host=host, port=port, reload=reload_enabled)


if __name__ == "__main__":
    main()
