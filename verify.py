"""Verify that English entries survive intact and that every sense displays Russian."""

import argparse
import json
import zipfile
from collections import Counter
from pathlib import Path

from build import TITLE, load_translations
from lexicon import bank_names, key_for, kind, nodes, senses, verify


def check_node(original, edited):
    if isinstance(original, list):
        if not isinstance(edited, list) or len(original) != len(edited):
            raise ValueError("Different list lengths")
        for a, b in zip(original, edited, strict=True):
            check_node(a, b)
    elif isinstance(original, dict):
        if not isinstance(edited, dict) or original.keys() != edited.keys():
            raise ValueError("Changed dictionary structure")
        for k, a in original.items():
            b = edited[k]
            if k == "content" and isinstance(b, list):
                children = [
                    n
                    for n in b
                    if not (isinstance(n, dict) and kind(n) == "russian-translation")
                ]
                if len(children) != len(b):
                    if not isinstance(a, list):
                        if len(children) != 1:
                            raise ValueError("Unexpected siblings")
                        b = children[0]
                    else:
                        b = children
            check_node(a, b)
    elif original != edited:
        raise ValueError("Changed source field")


def verify_output(cache, destination):
    source = cache / "jitendex-2026-11-23.zip"
    verify(source)
    catalog = load_translations(cache)
    counts = Counter()
    seen = set()
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(destination) as out:
        if set(src.namelist()) != set(out.namelist()):
            raise ValueError("Missing resources")
        metadata = json.loads(out.read("index.json"))
        if metadata["title"] != TITLE or "Yuri Katkov" not in metadata["attribution"]:
            raise ValueError("Missing edition metadata")
        if metadata.get("isUpdatable"):
            if (destination.parent / "yomitan.json").read_bytes() != out.read(
                "index.json"
            ):
                raise ValueError("Update manifest differs from the installed index")
            if not metadata["downloadUrl"].endswith("/" + destination.name):
                raise ValueError("Update manifest points to a different archive")
        banks = set(bank_names(src))
        for name in src.namelist():
            if name not in banks:
                if name not in ("index.json", "styles.css") and src.read(
                    name
                ) != out.read(name):
                    raise ValueError(f"Modified upstream resource: {name}")
                continue
            for a, b in zip(
                json.loads(src.read(name)), json.loads(out.read(name)), strict=True
            ):
                counts["lookup_rows"] += 1
                if a[6] <= 0:
                    if a != b:
                        raise ValueError("Changed redirect")
                    continue
                check_node(a, b)
                for (sa, pos), (sb, _) in zip(senses(a), senses(b), strict=True):
                    key = key_for(a, sa, pos)
                    seen.add(key)
                    added = [n for n in nodes(sb) if kind(n) == "russian-translation"]
                    if (
                        len(added) != 1
                        or added[0].get("lang") != "ru"
                        or added[0]["content"] != catalog[key]["ru"]
                    ):
                        raise ValueError(f"Bad translation for {a[0]} {key}")
                    english_nodes = [
                        n
                        for n in nodes(sb)
                        if kind(n) in ("glossary", "info-gloss-content")
                    ]
                    adjacent = any(
                        isinstance(n.get("content"), list)
                        and any(
                            prev is english_nodes[-1] and item is added[0]
                            for prev, item in zip(n["content"], n["content"][1:])
                        )
                        for n in nodes(sb)
                    )
                    if not adjacent:
                        raise ValueError(
                            f"Russian line in the wrong position for {a[0]}"
                        )
                    counts["translated_sense_instances"] += 1
    if seen != catalog.keys():
        raise ValueError("Coverage mismatch")
    print(dict(counts), len(seen), "verified contextual meanings")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    verify_output(args.cache, args.archive)
