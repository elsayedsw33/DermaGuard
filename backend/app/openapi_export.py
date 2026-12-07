"""Export FastAPI's current OpenAPI document for frontend type generation."""

import json
from pathlib import Path

from app.main import create_app


def main() -> None:
    """Write the current API schema beside the backend configuration."""

    output_path = Path(__file__).resolve().parents[1] / "openapi.json"
    output_path.write_text(json.dumps(create_app().openapi(), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote OpenAPI schema to {output_path}")


if __name__ == "__main__":
    main()
