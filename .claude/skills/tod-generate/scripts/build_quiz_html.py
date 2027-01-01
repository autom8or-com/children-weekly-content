#!/usr/bin/env python3
"""
TOD Quiz Sunday: phone quiz + leader pack builder

Builds two self-contained, offline HTML files from a QUIZ spec:
  - the quiz, which every teen opens on their own phone. They type their name,
    group and seat; the seat picks variant A, B or C (seats 1, 2, 3 always
    differ), questions and options are shuffled per teen, and the phone marks
    and locks the quiz on submit.
  - the leader pack: how to run it, all three answer keys, the debrief, and
    printable A, B and C sheets for teens without a phone.

Spec: passage, translation, date, cohort, minutes, sections, closing, debrief,
variants: {"A": [{"q", "options": [4], "answer": 0-3, "ref", "level"}], "B": [...], "C": [...]}

Usage: python3 build_quiz_html.py <spec.json> <quiz.html> <leader.html>
"""

import html
import json
import sys
from datetime import date
from pathlib import Path

from build_game_html import HEAD_FONT, THEMES, font_css

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "assets" / "quiz_template.html"
LETTERS = "ABCD"


def _salt(key):
    return sum(key.encode()) % 97


def build_quiz(spec: dict, output: Path):
    theme = THEMES[spec["cohort"]]
    day = date.fromisoformat(spec["date"])
    key = f"tod-quiz-{spec['date']}-{spec['cohort']}"
    salt = _salt(key)
    variants = {}
    for v, qs in spec["variants"].items():
        variants[v] = {"q": [{"q": q["q"], "o": q["options"]} for q in qs],
                       "k": [(q["answer"] + (i * 3 + salt) % 4) % 4 for i, q in enumerate(qs)]}
    data = {"name": theme["name"], "date": f"{day.day} {day:%B}", "passage": spec["passage"].replace("-", "–"),
            "translation": spec.get("translation", "KJV"), "minutes": spec.get("minutes", 40), "key": key,
            "salt": salt, "closing": spec["closing"], "v": variants}
    page = TEMPLATE.read_text(encoding="utf-8")
    for k, value in {
        "/*FONTS*/": font_css([HEAD_FONT] + theme["fonts"]),
        "__MAIN__": theme["main"], "__TINT__": theme["tint"], "__RADIUS__": theme["radius"],
        "__WEIGHT__": theme["weight"], "__READ__": theme["read"],
        "__TITLE__": html.escape(f"{theme['name']} quiz: {data['passage']}"),
        "__DATA__": json.dumps(data, ensure_ascii=False).replace("</", "<\\/"),
    }.items():
        page = page.replace(k, value)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding="utf-8")


def build_leader(spec: dict, output: Path):
    theme = THEMES[spec["cohort"]]
    day = date.fromisoformat(spec["date"])
    e = html.escape
    passage = spec["passage"].replace("-", "–")
    n = len(spec["variants"]["A"])
    parts = [f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(theme['name'])} quiz leader pack: {e(passage)}</title>
<style>{font_css([HEAD_FONT] + theme['fonts'])}
:root{{--main:{theme['main']};--tint:{theme['tint']};--ink:#1B1F3B}}
*{{box-sizing:border-box}}body{{margin:0;color:var(--ink);font-family:'Bricolage Grotesque',Arial,sans-serif;line-height:1.45}}
.wrap{{max-width:860px;margin:0 auto;padding:20px 16px 40px}}
h1{{color:var(--main);font-size:38px;line-height:1.1;margin:0 0 4px}}h2{{color:var(--main);font-size:24px;margin:28px 0 8px}}
h3{{font-size:18px;margin:18px 0 6px}}p,li{{font-size:16px}}.read{{font-family:{theme['read']}}}
.box{{background:var(--tint);border-radius:6px;padding:12px 14px}}
table{{width:100%;border-collapse:collapse;font-size:15px}}td,th{{border:1px solid #bbb;padding:6px 8px;vertical-align:top;text-align:left}}
th{{background:var(--main);color:#fff}}td.n{{width:34px;text-align:center}}td.r{{width:96px;white-space:nowrap}}
nav a{{display:inline-block;margin:4px 8px 4px 0;padding:8px 12px;border:2px solid var(--ink);border-radius:6px;color:var(--ink);text-decoration:none;font-weight:600}}
.sheet{{break-before:page}}.sheet ol{{padding-left:22px}}.sheet li{{margin:0 0 10px;font-family:{theme['read']}}}
.sheet .o{{display:block;margin-left:6px}}.line{{margin:12px 0;border-bottom:1px solid #999;height:22px}}
@media print{{nav,.noprint{{display:none}}.wrap{{max-width:none;padding:0}}h2{{margin-top:12px}}.sheet li{{break-inside:avoid}}}}
</style></head><body><div class="wrap">
<h1>{e(theme['name'])} Quiz Sunday: {e(passage)}</h1>
<p>{day.day} {day:%B %Y} · {e(spec.get('translation', 'KJV'))} · {n} questions · {spec.get('minutes', 40)} minutes</p>
<nav class="noprint"><a href="#run">How to run it</a><a href="#keys">Answer keys</a><a href="#debrief">Debrief</a><a href="#sheetA">Print A</a><a href="#sheetB">Print B</a><a href="#sheetC">Print C</a></nav>
<h2 id="run">How to run it</h2><ol>
<li>Share the quiz file in the teens' group the day before. It works offline once downloaded.</li>
<li>Seat the teens in your two groups and give every seat a number in each group, counting along each row of three.</li>
<li>Each teen opens the file, types their name, group and seat number, and starts. The seat picks the variant: seats 1, 4, 7… get A, seats 2, 5, 8… get B, seats 3, 6, 9… get C, so any three sitting together have different variants. Questions and options are also shuffled on each phone.</li>
<li>Teens without a phone take a printed sheet. Give the variant that matches their seat using the same rule.</li>
<li>When a teen submits, the phone locks and shows the score, the variant and a check code. Write down the score for each teen.</li>
<li>After {spec.get('minutes', 40)} minutes, stop and go through the answers with the debrief below.</li></ol>
<p class="box">Phones show options in a shuffled order, so read out the answer words, not the letters. The letters in the keys below match the printed sheets.</p>
<h2>Sections</h2><ol>"""]
    parts += [f"<li>{e(s['title'])} ({e(s['verses'])})</li>" for s in spec["sections"]]
    parts.append('</ol><h2 id="keys">Answer keys</h2>')
    for v, qs in spec["variants"].items():
        parts.append(f"<h3>Variant {v}</h3><table><tr><th>#</th><th>Answer</th><th>Verse</th></tr>")
        parts += [f'<tr><td class="n">{i}</td><td>{LETTERS[q["answer"]]}) {e(q["options"][q["answer"]])}</td>'
                  f'<td class="r">{e(q["ref"])}</td></tr>' for i, q in enumerate(qs, 1)]
        parts.append("</table>")
    parts.append('<h2 id="debrief">Debrief</h2><ol>')
    parts += [f"<li>{e(d)}</li>" for d in spec["debrief"]]
    parts.append(f'</ol><p class="box read">{e(spec["closing"])}</p>')
    for v, qs in spec["variants"].items():
        parts.append(f'<section class="sheet" id="sheet{v}"><h2>{e(theme["name"])} Quiz: {e(passage)} · Variant {v}</h2>'
                     '<p>Name: <span class="line" style="display:inline-block;width:60%"></span></p>'
                     '<p>Group and seat: <span class="line" style="display:inline-block;width:30%"></span></p><ol>')
        for q in qs:
            opts = "".join(f'<span class="o">{LETTERS[i]}) {e(o)}</span>' for i, o in enumerate(q["options"]))
            parts.append(f"<li>{e(q['q'])}{opts}</li>")
        parts.append("</ol></section>")
    parts.append("</div></body></html>")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("".join(parts), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    build_quiz(spec, Path(sys.argv[2]))
    build_leader(spec, Path(sys.argv[3]))
    print(f"Saved: {sys.argv[2]} and {sys.argv[3]}")
