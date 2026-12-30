#!/usr/bin/env python3
"""Download the Doorway font themes (Google Fonts, SIL Open Font License) into hosting/public/_fonts
and write factory/fonts.json, which the template uses to build @font-face rules.

  fonts.py      download every font in THEMES (skips files already there)
"""
import json
import re
import urllib.request
from pathlib import Path

PROJECT = Path.home() / "project-doorway"
OUT = PROJECT / "hosting/public/_fonts"
MANIFEST = PROJECT / "factory/fonts.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0 Safari/537.36"

# family -> weights to fetch
FAMILIES = {
    "Oswald": [500, 600, 700],
    "Source Sans 3": [400, 600, 700],
    "Barlow Condensed": [600, 700],
    "Barlow": [400, 600],
    "DM Serif Display": [400],
    "DM Sans": [400, 600, 700],
    "Cormorant Garamond": [600, 700],
    "Jost": [400, 500, 600],
    "Lexend": [500, 600, 700],
    "Fraunces": [600, 700],
}

# theme -> heading/body families and the small style differences between them
THEMES = {
    "rugged":   {"head": "Oswald", "body": "Source Sans 3", "head_weight": 700, "h2_weight": 600, "upper_ui": True,  "head_spacing": ".01em", "fallback_head": "Arial Narrow, sans-serif"},
    "sporty":   {"head": "Barlow Condensed", "body": "Barlow", "head_weight": 700, "h2_weight": 700, "upper_ui": True, "head_spacing": ".01em", "fallback_head": "Arial Narrow, sans-serif"},
    "warm":     {"head": "DM Serif Display", "body": "DM Sans", "head_weight": 400, "h2_weight": 400, "upper_ui": False, "head_spacing": "0", "fallback_head": "Georgia, serif"},
    "elegant":  {"head": "Cormorant Garamond", "body": "Jost", "head_weight": 700, "h2_weight": 600, "upper_ui": False, "head_spacing": ".01em", "fallback_head": "Georgia, serif"},
    "clean":    {"head": "Lexend", "body": "Source Sans 3", "head_weight": 600, "h2_weight": 600, "upper_ui": False, "head_spacing": "-.01em", "fallback_head": "system-ui, sans-serif"},
    "friendly": {"head": "Fraunces", "body": "DM Sans", "head_weight": 700, "h2_weight": 600, "upper_ui": False, "head_spacing": "0", "fallback_head": "Georgia, serif"},
}


def slug(family):
    return re.sub(r"[^a-z0-9]+", "-", family.lower()).strip("-")


def fetch(family, weights):
    q = family.replace(" ", "+") + ":wght@" + ";".join(map(str, weights))
    req = urllib.request.Request(f"https://fonts.googleapis.com/css2?family={q}&display=swap", headers={"User-Agent": UA})
    css = urllib.request.urlopen(req, timeout=30).read().decode()
    faces = []
    # keep only the latin subset blocks
    for block in re.findall(r"/\* latin \*/\s*@font-face\s*{([^}]*)}", css):
        w = re.search(r"font-weight:\s*(\d+)", block).group(1)
        url = re.search(r"url\((https:[^)]+)\)", block).group(1)
        faces.append((int(w), url))
    files = {}
    for w, url in faces:
        files.setdefault(url, []).append(w)
    out = []
    for url, ws in files.items():
        name = f"{slug(family)}-{min(ws)}" + (f"-{max(ws)}" if len(ws) > 1 else "") + ".woff2"
        path = OUT / name
        if not path.exists():
            path.write_bytes(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30).read())
        weight = f"{min(ws)} {max(ws)}" if len(ws) > 1 else str(ws[0])
        out.append({"family": family, "file": name, "weight": weight})
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    faces = {}
    for family, weights in FAMILIES.items():
        faces[family] = fetch(family, weights)
        print(family, [f["file"] for f in faces[family]])
    themes = {}
    for name, t in THEMES.items():
        themes[name] = {**t, "faces": faces[t["head"]] + ([] if t["body"] == t["head"] else faces[t["body"]])}
    MANIFEST.write_text(json.dumps(themes, indent=1) + "\n")
    print("wrote", MANIFEST)


if __name__ == "__main__":
    main()
