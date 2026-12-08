#!/usr/bin/env python3
"""
TOD Game Sunday: interactive HTML game builder

Builds one self-contained, offline HTML file from a GAME spec (same JSON shape
as build_game.js, plus optional "teams" and "translation").

Usage: python3 build_game_html.py <spec.json> <output.html>
"""

import base64
import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONTS = HERE.parent / "assets" / "fonts"
TEMPLATE = HERE.parent / "assets" / "game_template.html"
KJV = Path(__file__).resolve().parents[4] / "config" / "kjv" / "kjv.json"

THEMES = {
    "TEENS": {"name": "Teens", "main": "#2B2A6B", "tint": "#E8E8F4", "radius": "3px", "weight": "600",
              "read": "Literata, Georgia, serif", "fonts": [("Literata", "200 900", "literata-latin-wght-normal.woff2")]},
    "PRE-TEENS": {"name": "Pre-teens", "main": "#0B7462", "tint": "#DBEFEA", "radius": "12px", "weight": "800",
                  "read": "Andika, Verdana, sans-serif", "fonts": [("Andika", "400", "andika-latin-400-normal.woff2"),
                                                                  ("Andika", "700", "andika-latin-700-normal.woff2")]},
}
HEAD_FONT = ("Bricolage Grotesque", "200 800", "bricolage-grotesque-latin-wght-normal.woff2")


def font_css(fonts):
    out = []
    for family, weight, name in fonts:
        data = base64.b64encode((FONTS / name).read_bytes()).decode()
        out.append(f"@font-face{{font-family:'{family}';font-weight:{weight};"
                   f"src:url(data:font/woff2;base64,{data}) format('woff2')}}")
    return "\n".join(out)


def build(spec: dict, output: Path):
    theme = THEMES[spec["cohort"]]
    day = date.fromisoformat(spec["date"])
    psalm = json.loads(KJV.read_text(encoding="utf-8"))["Psalms"]["19"][6:11]
    data = {
        "name": theme["name"], "date": f"{day.day} {day:%B}", "passage": spec["passage"].replace("-", "–"),
        "translation": spec.get("translation", "KJV"), "teams": spec.get("teams", 2), "psalm": psalm,
        "key": f"tod-{spec['date']}-{spec['cohort']}", "closing": spec["closing"],
        "r1": [{"q": f"“{r['phrase']}”", "a": r["reference"]} for r in spec["round1"]],
        "r2": [{"q": r["question"], "a": r["answer"]} for r in spec["round2"]],
        "r3": [{"q": r["statement"], "a": r["explanation"], "t": r["answer"] == "TRUE"} for r in spec["round3"]],
    }
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, value in {
        "/*FONTS*/": font_css([HEAD_FONT] + theme["fonts"]),
        "__MAIN__": theme["main"], "__TINT__": theme["tint"], "__RADIUS__": theme["radius"],
        "__WEIGHT__": theme["weight"], "__READ__": theme["read"],
        "__TITLE__": f"{theme['name']} game: {data['passage']}",
        "__DATA__": json.dumps(data, ensure_ascii=False).replace("</", "<\\/"),
    }.items():
        html = html.replace(key, value)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    build(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), Path(sys.argv[2]))
    print(f"Saved: {sys.argv[2]}")
