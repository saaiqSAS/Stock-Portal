import json
import re
from pathlib import Path
from django.conf import settings
from django.templatetags.static import static

DEFAULT = {"school_name": "Your School", "primary_color": "#9900CC", "port": 8765, "logo_mark": "", "logo_full": ""}
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

def load_branding():
    try: raw = json.loads((Path(settings.DATA_DIR) / "portal_settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError): raw = {}
    value = dict(DEFAULT); value.update(raw if isinstance(raw, dict) else {})
    color = value["primary_color"] if COLOR_RE.fullmatch(str(value["primary_color"])) else DEFAULT["primary_color"]
    return {"school_name": str(value["school_name"]).strip()[:100] or "Your School", "primary_color": color,
            "logo_mark_url": "", "logo_full_url": "", "default_logo_url": static("stock/icon-512.png"),
            "favicon_url": static("stock/icon-32.png"), "favicon_ico_url": static("stock/favicon.ico"),
            "apple_touch_icon_url": static("stock/icon-512.png"), "dark_color": "#550066"}

def brand_context(request): return {"portal_brand": load_branding()}
