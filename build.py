"""Build a complete bilingual Yomitan archive from the pinned English source."""

import argparse
import json
import re
import zipfile
from collections import Counter
from pathlib import Path

from lexicon import add_translation, key_for, senses, verify

BASE = Path(__file__).resolve().parent
TITLE = "Jitendex EN + RU"
REVISION = "2026.11.23.1"
RUSSIAN_CSS = """
div[data-sc-content="russian-translation"] {
    margin: 0.05em 0 0.48em 0.3em;
    padding-left: 0.65em;
    border-left: 2px solid #598774;
}
"""
CREDIT = """
Bilingual adaptation under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/).
English source: Jitendex, Stephen Kraus, https://jitendex.org/.
Russian source for matched senses: Колобок 400k v1.0.1, Yuri Katkov,
https://github.com/ganqqwerty/jp-ru-kolobok-dictionary/releases/tag/v1.0.1 .
Changes: aligned definitions by Japanese entry and English sense, added or edited Russian translations,
retained the English definitions and examples, and added bilingual formatting.
Source acknowledgements: https://jitendex.org/pages/legal.html .
"""


def records(path):
    with path.open(encoding="utf-8") as file:
        for line in file:
            if line.strip():
                yield json.loads(line)


def load_translations(cache):
    catalog = {r["key"]: r for r in records(cache / "catalog.jsonl")}
    edited = set()
    for path in sorted((BASE / "translations").glob("*.jsonl")):
        for row in records(path):
            key = row["key"]
            src = catalog[key]
            if key in edited or row["entry"] != src["entry"] or row["en"] != src["en"]:
                raise ValueError(f"Ambiguous or stale edit: {path}, {key}")
            src["ru"] = row["ru"]
            src["source"] = row["source"]
            edited.add(key)
    missing = [r for r in catalog.values() if not r.get("ru", "").strip()]
    if missing:
        raise ValueError(
            f"Missing Russian definitions: {len(missing)}; first: {missing[0]['word']} {missing[0]['en']}"
        )
    return catalog


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def build(cache, output, release_base=None):
    catalog = load_translations(cache)
    original = cache / "jitendex-2026-11-23.zip"
    verify(original)
    output.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    total = 0
    draft = output.with_suffix(".partial")
    with (
        zipfile.ZipFile(original) as src,
        zipfile.ZipFile(
            draft, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=7
        ) as dest,
    ):
        for name in sorted(src.namelist()):
            data = src.read(name)
            if re.fullmatch(r"term_bank_\d+\.json", name):
                bank = json.loads(data)
                for row in bank:
                    if row[6] <= 0:
                        continue
                    for sense, pos in senses(row):
                        key = key_for(row, sense, pos)
                        add_translation(sense, catalog[key]["ru"])
                        seen.add(key)
                        total += 1
                data = encode(bank)
            elif name == "index.json":
                meta = json.loads(data)
                meta.update(
                    title=TITLE,
                    revision=REVISION,
                    url="https://github.com/AntonKoder/jitendex-en-ru",
                    author="Stephen Kraus, Yuri Katkov and the Jitendex EN + RU contributors",
                    description="К каждому английскому словарному значению добавлен русский перевод. Включает машинные переводы. Японские примеры и их английские переводы сохранены.",
                    isUpdatable=False,
                )
                meta.pop("indexUrl", None)
                meta.pop("downloadUrl", None)
                if release_base:
                    base = release_base.rstrip("/")
                    meta.update(
                        isUpdatable=True,
                        indexUrl=base + "/yomitan.json",
                        downloadUrl=base + "/" + output.name,
                    )
                meta["attribution"] += "\n" + CREDIT
                data = encode(meta)
            elif name == "styles.css":
                data += RUSSIAN_CSS.encode()
            info = zipfile.ZipInfo(name, date_time=(2026, 11, 23, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            dest.writestr(info, data, compresslevel=7)
    if seen != catalog.keys():
        raise ValueError("Catalog and output sense keys differ")
    with zipfile.ZipFile(draft) as result:
        if result.testzip() is not None:
            raise ValueError("ZIP integrity failure")
        index_data = result.read("index.json")
    draft.replace(output)
    if release_base:
        (output.parent / "yomitan.json").write_bytes(index_data)
    print(f"{len(seen):,} contextual keys; {total:,} rendered translations.")
    print(Counter(r["source"] for r in catalog.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--release-base", help="Public URL for this edition's latest release assets"
    )
    args = parser.parse_args()
    build(args.cache, args.output, args.release_base)
