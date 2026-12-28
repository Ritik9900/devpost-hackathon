"""Start the backend for local development: `uv run python run.py`."""

import argparse
import os
from pathlib import Path

import uvicorn

BACKEND_DIR = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the backend locally.")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--reload", action="store_true", help="restart on code changes")
    args = parser.parse_args()

    # Settings reads .env from the working directory.
    os.chdir(BACKEND_DIR)
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host="127.0.0.1",
        port=args.port,
        reload=args.reload,
        reload_dirs=[str(BACKEND_DIR / "app")] if args.reload else None,
    )


if __name__ == "__main__":
    main()
