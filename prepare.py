"""Align the pinned bilingual evidence and identify senses which need translation."""

import argparse
import re
from collections import Counter
from pathlib import Path

from lexicon import (
    flat,
    glosses,
    jsonline,
    key_for,
    kind,
    nodes,
    notes,
    rows,
    senses,
    tags,
    verify,
)

CYRILLIC = re.compile(r"[А-ЯЁа-яё]")


def markers(sense, pos):
    examples = tuple(flat(n) for n in nodes(sense) if kind(n) == "example-sentence-a")
    return pos, tags(sense), examples


def evidence(cache):
    localized = {}
    for row in rows(cache / "kolobok-1.0.1.zip"):
        if row[6] <= 0:
            continue
        index = (row[6], row[0], row[1])
        values = [(markers(s, pos), glosses(s)) for s, pos in senses(row)]
        if index in localized and localized[index] != values:
            raise ValueError(f"Ambiguous Russian entry: {index}")
        localized[index] = values
    matches = {}
    preferred = {}
    for row in rows(cache / "jitendex-2026-07-09.zip"):
        if row[6] <= 0:
            continue
        localized_senses = localized.get((row[6], row[0], row[1]))
        original = list(senses(row))
        if not localized_senses or len(original) != len(localized_senses):
            continue
        for (eng, pos), (signature, russian) in zip(original, localized_senses):
            if markers(eng, pos) != signature:
                continue
            value = ", ".join(dict.fromkeys(russian))
            if not CYRILLIC.search(value):
                continue
            key = key_for(row, eng, pos)
            # Kolobok sometimes phrases the same sense differently for a rarer spelling.
            # Keep the localized text for the exact spelling/reading of the current term.
            matches[(key, row[0], row[1])] = value
            if key not in preferred or row[4] > preferred[key][0]:
                preferred[key] = (row[4], value)
    return matches, preferred


def prepare(cache, output):
    for archive in (
        "kolobok-1.0.1.zip",
        "jitendex-2026-07-09.zip",
        "jitendex-2026-11-23.zip",
    ):
        verify(cache / archive)
    forms, preferred = evidence(cache)
    print(
        f"Loaded {len(preferred):,} distinct aligned definitions from Kolobok",
        flush=True,
    )
    current = {}
    for row in rows(cache / "jitendex-2026-11-23.zip"):
        if row[6] <= 0:
            continue
        for sense, pos in senses(row):
            key = key_for(row, sense, pos)
            if key in current and current[key][0] >= row[4]:
                continue
            details = {
                "key": key,
                "entry": row[6],
                "word": row[0],
                "reading": row[1],
                "en": glosses(sense),
            }
            if key in preferred:
                details["ru"] = forms.get((key, row[0], row[1]), preferred[key][1])
                details["source"] = "kolobok-1.0.1"
            else:
                details["pos"] = pos
                details["tags"] = tags(sense)
                details["notes"] = notes(sense)
                details["example"] = next(
                    (flat(n) for n in nodes(sense) if kind(n) == "example-sentence-a"),
                    "",
                )
            current[key] = (row[4], details)
    output.mkdir(exist_ok=True, parents=True)
    ordered = sorted(
        (v for _, v in current.values()), key=lambda d: (d["entry"], d["key"])
    )
    for name, predicate in [
        ("catalog.jsonl", lambda d: True),
        ("pending.jsonl", lambda d: "ru" not in d),
    ]:
        path = output / name
        stage = path.with_suffix(".partial")
        with stage.open("w", encoding="utf-8", newline="\n") as f:
            for record in ordered:
                if predicate(record):
                    f.write(jsonline(record))
        stage.replace(path)
    print(
        f"{len(ordered):,} contextual keys, {len({v['entry'] for v in ordered}):,} Japanese entries"
    )
    print(Counter("aligned" if "ru" in v else "pending" for v in ordered))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    args = parser.parse_args()
    prepare(args.cache, args.cache)
