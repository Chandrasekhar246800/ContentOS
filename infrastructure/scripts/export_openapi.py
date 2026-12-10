"""Export FastAPI OpenAPI 3.1 specification to packages/api-contracts/openapi.json."""

import json
import os
from pathlib import Path

from contentos.infra.config import Settings
from contentos.main import create_app


def main() -> None:
    os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://user:pass@localhost:5432/contentos")
    os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
    settings = Settings()  # type: ignore[call-arg]
    app = create_app(settings=settings)
    schema = app.openapi()

    repo_root = Path(__file__).resolve().parents[2]
    out_path = repo_root / "packages" / "api-contracts" / "openapi.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Exported OpenAPI schema to {out_path}")


if __name__ == "__main__":
    main()
