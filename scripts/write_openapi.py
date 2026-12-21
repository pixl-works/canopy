"""Write the API description the page's types are generated from."""

import json
import tempfile
from pathlib import Path

from canopy.server import create_app

TARGET = Path(__file__).parents[1] / "web/src/api/openapi.json"


def described() -> str:
    with tempfile.TemporaryDirectory() as folder:
        return json.dumps(create_app(Path(folder)).openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(described(), "utf-8")
