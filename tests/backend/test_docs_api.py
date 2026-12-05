from pathlib import Path
import re

from fastapi.testclient import TestClient

from backend.app.api.docs import operator_guide_path
from backend.app.main import app

ROOT = Path(__file__).resolve().parents[2]


def test_the_production_image_contains_the_guide_the_endpoint_serves() -> None:
    """This drawer worked in a checkout and 404'd in the image for its whole life.

    The endpoint reads a path on disk; the Dockerfile decides what is on disk.
    Nothing connected the two, so moving or forgetting the file broke the
    feature silently and only in production.
    """
    guide = operator_guide_path()
    assert guide.is_file(), f"{guide} does not exist in the checkout"

    relative = guide.relative_to(ROOT).as_posix()
    dockerfile = (ROOT / "Dockerfile.backend.prod").read_text(encoding="utf-8")
    copied = re.search(rf"^COPY\s+{re.escape(relative)}\s", dockerfile, re.M)
    assert copied, f"Dockerfile.backend.prod does not COPY {relative}; the drawer will 404 in the image"


def test_operator_guide_markdown_is_served_from_api() -> None:
    with TestClient(app) as client:
        response = client.get("/api/docs/operator-guide.md")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "# Vantage Operator Guide" in response.text
