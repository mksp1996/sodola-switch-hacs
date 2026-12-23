"""Conservative firmware catalog parser; never downloads or flashes firmware."""
from html.parser import HTMLParser
import re
from .const import FIRMWARE_CATALOG_URL

MODEL = "SL510S-4T2XS"
VERSION = re.compile(r"(?<![A-Za-z0-9])(?:v\s*|version\s+)(\d+(?:\.\d+){1,3})(?![\d.])", re.I)

class _Entries(HTMLParser):
    """Read only list entries; avoid menus, scripts and unrelated models."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag in ("li", "p", "tr"):
            self.stack.append((tag, []))
        elif tag == "br" and self.stack:
            self.stack[-1][1].append(" ")

    def handle_data(self, data):
        for _, chunks in self.stack:
            chunks.append(data)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            _, chunks = self.stack.pop()
            self.rows.append(" ".join("".join(chunks).split()))

def parse_catalog(page, model=MODEL):
    """Identify exact model entries and explicit versions, not encoded filenames."""
    parser = _Entries()
    parser.feed(page)
    matched = []
    pattern = re.compile(r"^" + re.escape(model) + r"\s*:\s*(.+)$", re.I)
    for row in parser.rows:
        match = pattern.fullmatch(row)
        if match:
            matched.append(match.group(1).strip())
    candidates = list(dict.fromkeys(matched))
    if len(candidates) != 1:
        return {"status": "not_listed" if not candidates else "ambiguous", "latest_version": None}
    info = candidates[0]
    if re.fullmatch(r"no\s+update\.?\s*", info, re.I):
        return {"status": "no_public_update", "latest_version": None}
    # Only an explicitly dotted version can be compared. A filename such as
    # HRRF_F11134... has no documented conversion to 1.1.1.34.
    versions = {match.group(1) for match in VERSION.finditer(info)}
    if re.fullmatch(r"\d+(?:\.\d+){1,3}", info):
        versions.add(info)
    return {"status": "firmware_listed", "latest_version": versions.pop() if len(versions) == 1 else None}

def dotted_version(value):
    """Compare only unambiguous numeric versions, not an arbitrary sysDescr."""
    if not isinstance(value, str) or not re.fullmatch(r"v?\d+(?:\.\d+){1,3}", value.strip(), re.I):
        return None
    parts = tuple(int(part) for part in value.strip().lower().lstrip("v").split("."))
    return parts + (0,) * (4 - len(parts))

def is_newer(latest, installed):
    a, b = dotted_version(latest), dotted_version(installed)
    return a is not None and b is not None and a > b

def is_target_model(system):
    from .const import MODEL_OID
    return system.get("model", "").strip().upper() == MODEL or str(system.get("object_id", "")).lstrip(".") == MODEL_OID
