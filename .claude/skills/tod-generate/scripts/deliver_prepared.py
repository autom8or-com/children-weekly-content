#!/usr/bin/env python3
"""
TOD: deliver a prepared (already approved) Game or Quiz Sunday

For a rotation entry that has a "prepared" folder, this:
  1. checks the specs against config/kjv/kjv.json: every Find & Quote phrase for a
     game, and every question's structure and verse reference for a quiz
  2. builds the HTML files for each cohort (no Word documents): one game, or a
     phone quiz plus a leader pack (answer keys and printable sheets)
  3. archives the files in NocoDB (a failure here is a warning, not a stop)
  4. posts the files to the Telegram topic as attachments, in one message group

Nothing is sent if step 1 or 2 fails. The Telegram post is never retried
automatically, so the group cannot receive it twice from one run.

Usage
-----
  python3 deliver_prepared.py 2026-12-13                   real delivery
  python3 deliver_prepared.py 2026-12-13 --dry-run         check and build only
  python3 deliver_prepared.py 2026-12-13 --test-chat ID    send to a private chat
                                                           (no NocoDB, no topic)

Env: TELEGRAM_BOT_TOKEN, TELEGRAM_GROUP_CHAT_ID, TELEGRAM_TOPIC_ID, NOCODB_*
"""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

from build_game_html import build
from build_quiz_html import build_leader, build_quiz

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
COHORTS = {"teens": ("TEENS", "Teens"), "preteens": ("PRE-TEENS", "Preteens")}


def norm(text):
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip()


def check(spec, entry, cohort):
    """Return a list of problems. Empty means safe to send."""
    bad = []
    if spec["date"] != entry["date"] or spec["cohort"] != COHORTS[cohort][0]:
        bad.append("date or cohort does not match the schedule")
    if spec["passage"] != entry[cohort]["passage"]:
        bad.append(f"passage {spec['passage']} is not the scheduled {entry[cohort]['passage']}")
    if spec.get("extra") != "Psalms 19:7-11":
        bad.append("Psalms 19:7-11 is missing")
    quiz = entry["activity"] == "QUIZ"
    if quiz:
        variants = spec.get("variants", {})
        if sorted(variants) != ["A", "B", "C"]:
            return bad + ["a quiz needs variants A, B and C"]
        if len({len(q) for q in variants.values()}) != 1 or len(variants["A"]) < 10:
            bad.append("variants A, B and C must have the same number of questions, at least 10")
        for v, qs in variants.items():
            for i, q in enumerate(qs, 1):
                opts = q.get("options", [])
                if len(opts) != 4 or len(set(opts)) != 4 or not all(o.strip() for o in opts):
                    bad.append(f"variant {v} question {i} needs 4 different options")
                if q.get("answer") not in (0, 1, 2, 3):
                    bad.append(f"variant {v} question {i} answer must be 0, 1, 2 or 3")
        if not spec.get("debrief") or not spec.get("closing"):
            bad.append("a quiz needs debrief questions and a closing")
    else:
        for name in ("round1", "round2", "round3"):
            if len(spec[name]) != 5:
                bad.append(f"{name} must have 5 items")
        if any(r["answer"] not in ("TRUE", "FALSE") for r in spec["round3"]):
            bad.append("round3 answers must be TRUE or FALSE")
    if spec.get("translation") != "KJV":
        return bad + ["translation must be KJV, the only text this check has"]

    kjv = json.loads((ROOT / "config/kjv/kjv.json").read_text(encoding="utf-8"))
    verses = {}
    # A passage is one or more parts joined by " & ", e.g. "Mark 4", "1 John 4-5" or
    # "2 John & 3 John". A part with no chapter is a one-chapter book.
    for part in spec["passage"].split(" & "):
        m = re.fullmatch(r"(.+?)(?: (\d+(?:-\d+)?))?", part.strip())
        book, chapters = m.group(1), m.group(2)
        if book not in kjv:
            return bad + [f"{book} is not in config/kjv/kjv.json"]
        if chapters is None:
            if len(kjv[book]) != 1:
                return bad + [f"{part} needs a chapter number"]
            chapters = "1"
        ends = [int(n) for n in chapters.split("-")]
        verses.update({f"{book} {c}:{i}": norm(v) for c in range(ends[0], ends[-1] + 1)
                       for i, v in enumerate(kjv[book][str(c)], 1)})
    if quiz:
        for v, qs in spec["variants"].items():
            for i, q in enumerate(qs, 1):
                first = re.split(r"[-,]", q.get("ref", ""))[0].strip()
                if first not in verses:
                    bad.append(f"variant {v} question {i}: {q.get('ref')} is not a verse in {spec['passage']}")
        return bad
    for r in spec["round1"]:
        hits = [ref for ref, v in verses.items() if norm(r["phrase"]) in v]
        if hits != [r["reference"]]:
            bad.append(f"\"{r['phrase']}\" should be {r['reference']}; KJV has it at {hits or 'no verse'}")
    return bad


def archive(path, cohort, entry, file_type):
    cmd = [sys.executable, str(HERE / "nocodb_upload.py"), "--file", str(path), "--sunday-date", entry["date"],
           "--cohort", COHORTS[cohort][0], "--activity", entry["activity"], "--passage", entry[cohort]["passage"],
           "--file-type", file_type]
    try:
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if run.returncode == 0:
            print(f"NocoDB: archived {path.name}")
            return
        why = run.stderr.strip().splitlines()[-1:] or ["unknown error"]
    except subprocess.TimeoutExpired:
        why = ["timed out"]
    print(f"WARNING: NocoDB archive failed for {path.name}: {why[0]}", file=sys.stderr)


def send(files, caption, chat, topic):
    import requests
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    media = [{"type": "document", "media": f"attach://f{i}"} for i in range(len(files))]
    media[-1]["caption"] = caption
    data = {"chat_id": chat, "media": json.dumps(media)}
    if topic:
        data["message_thread_id"] = topic
    try:
        resp = requests.post(f"https://api.telegram.org/bot{token}/sendMediaGroup", data=data, timeout=120,
                             files={f"f{i}": (p.name, p.read_bytes(), "text/html") for i, p in enumerate(files)})
        body = resp.json()
    except (requests.RequestException, ValueError) as err:
        # Only the error type: the full message would print the bot token.
        sys.exit(f"UNCERTAIN: {type(err).__name__} while sending. Check the Telegram topic before running again.")
    if not body.get("ok"):
        sys.exit(f"NOT SENT: Telegram said: {body.get('description')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("date")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--test-chat")
    args = ap.parse_args()

    schedule = json.loads((ROOT / "config/rotation.json").read_text(encoding="utf-8"))["schedule"]
    entry = next((e for e in schedule if e["date"] == args.date), None)
    if not entry or not entry.get("prepared"):
        sys.exit(f"NOT SENT: {args.date} has no prepared content in config/rotation.json.")

    specs = {c: json.loads((ROOT / entry["prepared"] / f"{c}.json").read_text(encoding="utf-8")) for c in COHORTS}
    problems = [f"{c}: {p}" for c, spec in specs.items() for p in check(spec, entry, c)]
    if problems:
        sys.exit("NOT SENT: fix these first:\n- " + "\n- ".join(problems))
    print("Checks passed: schedule, structure and " + ("every question and verse reference" if entry["activity"] == "QUIZ" else "every Find & Quote phrase") + " (KJV).")

    files = []  # (path, cohort, NocoDB file type)
    quiz = entry["activity"] == "QUIZ"
    for c, spec in specs.items():
        slug = re.sub(r"[^A-Za-z0-9-]", "", spec["passage"])
        folder = ROOT / "content" / c / f"{args.date}_{entry['activity']}_{slug}"
        if quiz:
            # The quiz file holds all three variants; the leader pack holds the keys.
            made = [(folder / f"Quiz_{COHORTS[c][1]}_{slug}.html", "QUIZ_VARIANT_A"),
                    (folder / f"Quiz_Leader_{COHORTS[c][1]}_{slug}.html", "QUIZ_ANSWER_KEYS")]
            build_quiz(spec, made[0][0])
            build_leader(spec, made[1][0])
        else:
            made = [(folder / f"Game_{COHORTS[c][1]}_{slug}.html", "GAME_SHEET")]
            build(spec, made[0][0])
        for path, kind in made:
            files.append((path, c, kind))
            print(f"Built: {path.relative_to(ROOT)}")
    if args.dry_run:
        print("Dry run: nothing archived or sent.")
        return

    chat = args.test_chat or os.environ.get("TELEGRAM_GROUP_CHAT_ID")
    if not os.environ.get("TELEGRAM_BOT_TOKEN") or not chat:
        sys.exit("NOT SENT: TELEGRAM_BOT_TOKEN or the chat ID is not set.")

    day = date.fromisoformat(args.date)
    how = ("Quiz files: share with the teens to open on their phones. Leader packs: answer keys and "
           "printable sheets, for teachers only. No internet is needed after download."
           if quiz else
           "Download on a laptop or phone and open in Chrome or Edge. No internet is needed after that. "
           "Arrow keys, a clicker or a swipe move the game along.")
    caption = (f"TOD {'Quiz' if quiz else 'Game'} Sunday, {day.day} {day:%B %Y}\n"
               f"Teens: {entry['teens']['passage']} + Psalms 19:7-11\n"
               f"Pre-Teens: {entry['preteens']['passage']} + Psalms 19:7-11\n\n" + how)
    paths = [f[0] for f in files]
    if args.test_chat:
        send(paths, "TEST\n" + caption, chat, None)
        print("Test sent.")
        return
    for path, c, kind in files:
        archive(path, c, entry, kind)
    send(paths, caption, chat, os.environ.get("TELEGRAM_TOPIC_ID"))
    print(f"SENT: {len(paths)} files posted to Telegram.")


if __name__ == "__main__":
    main()
