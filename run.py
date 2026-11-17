"""Start Lap Zero.

    python run.py           # http://localhost:8000
    python run.py --demo    # offline: publishes the demo season if needed, opens on it
"""

import argparse
import os

import uvicorn

from lapzero.config import API_HOST, API_PORT, DEMO_YEAR, PUBLISHED_DIR


def main() -> None:
    p = argparse.ArgumentParser(description="Run the Lap Zero web app.")
    p.add_argument("--demo", action="store_true", help="open on the offline demo season")
    p.add_argument("--host", default=API_HOST)
    p.add_argument("--port", type=int, default=API_PORT)
    a = p.parse_args()
    if a.demo:
        os.environ["LAPZERO_DEFAULT_YEAR"] = str(DEMO_YEAR)
        if not (PUBLISHED_DIR / str(DEMO_YEAR) / "season.json").exists():
            print("Publishing the demo season (first run only, ~40 s)...")
            from lapzero.pipeline import main as publish
            publish(["--demo"])
    print(f"Lap Zero on http://{a.host}:{a.port}")
    uvicorn.run("lapzero.api:app", host=a.host, port=a.port)


if __name__ == "__main__":
    main()
