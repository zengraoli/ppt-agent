"""Publish a showcase entry collected on this machine (data/showcase/<id>) as a shipped example (assets/demos/<slug>).
usage: python scripts/publish_demo.py SHOWCASE_ID --slug NAME [--allow-user-images] [--force]
Refuses decks with pictures found on the web, template-mode decks on imported / generated templates, the user's own pictures
without --allow-user-images, and anything over 3 MB. Pictures become JPEG ≤ 1600 px wide; assets/demos/NOTICE.md gets a section.
Set DATA_DIR when the showcase lives in another data directory."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services import showcase  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("showcase_id")
ap.add_argument("--slug", required=True)
ap.add_argument("--allow-user-images", action="store_true")
ap.add_argument("--force", action="store_true")
a = ap.parse_args()
try:
    r = showcase.publish(a.showcase_id, a.slug, a.allow_user_images, a.force)
except showcase.ShowcaseError as e:
    print("拒绝：" + str(e))
    sys.exit(1)
print(json.dumps({"slug": r["id"], "title": r["title"], "pages": r["pages"], "images": r["images"], "bytes": r["bytes"]}, ensure_ascii=False))
