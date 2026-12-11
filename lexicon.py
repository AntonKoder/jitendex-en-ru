"""Read lexical senses from a Jitendex-format Yomitan dictionary."""

import hashlib
import json
import re
import zipfile

SOURCES = {
    "jitendex-2026-11-23.zip": (
        "18d1821d46047dcdeebe6d57a5bd2aade2490fe18251ff1159d584b93a035e1e",
        "https://github.com/stephenmk/stephenmk.github.io/releases/download/2026.11.23.0/jitendex-yomitan.zip",
    ),
    "jitendex-2026-07-09.zip": (
        "807d911114af9d2154d270702972aafb2b6a6c2dc2400afa98db870d035c1a0b",
        "https://github.com/stephenmk/stephenmk.github.io/releases/download/2026.07.09.0/jitendex-yomitan.zip",
    ),
    "kolobok-1.0.1.zip": (
        "f0e8a6d8823398401994d0c7738aee4dca83b225bf276f9b08282cafbbac68b7",
        "https://github.com/ganqqwerty/jp-ru-kolobok-dictionary/releases/download/v1.0.1/jp-ru-kolobok-400k-v1.0.1-yomitan.zip",
    ),
}


def verify(path):
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    if digest != SOURCES[path.name][0]:
        raise ValueError(f"Wrong SHA-256 for {path.name}: {digest}")


def nodes(obj):
    if isinstance(obj, list):
        for item in obj:
            yield from nodes(item)
    elif isinstance(obj, dict):
        yield obj
        yield from nodes(obj.get("content"))


def kind(node):
    return node.get("data", {}).get("content")


def flat(obj):
    if isinstance(obj, str):
        return obj
    if isinstance(obj, list):
        return "".join(map(flat, obj))
    if isinstance(obj, dict):
        return flat(obj.get("content"))
    return ""


def senses(row):
    for group in nodes(row[5]):
        if kind(group) != "sense-group":
            continue
        pos = tuple(
            n["data"].get("code", "")
            for n in nodes(group)
            if kind(n) == "part-of-speech-info"
        )
        for sense in nodes(group):
            if kind(sense) == "sense":
                yield sense, pos


def glosses(sense):
    values = []
    for node in nodes(sense):
        if kind(node) == "glossary":
            children = node["content"]
            for child in children if isinstance(children, list) else [children]:
                values.append(flat(child))
        elif kind(node) == "info-gloss-content":
            values.append(flat(node))
    if not values or not all(values):
        raise ValueError(f"Missing definition: {sense}")
    return tuple(values)


def tags(sense):
    return tuple(
        (kind(n), n["data"].get("code", ""))
        for n in nodes(sense)
        if kind(n) in {"misc-info", "field-info", "dialect-info"}
    )


def notes(sense):
    return tuple(flat(n) for n in nodes(sense) if kind(n) == "sense-note-content")


def bank_names(archive):
    return sorted(
        (n for n in archive.namelist() if re.fullmatch(r"term_bank_\d+\.json", n)),
        key=lambda n: int(n[10:-5]),
    )


def rows(path):
    with zipfile.ZipFile(path) as archive:
        for bank in bank_names(archive):
            yield from json.loads(archive.read(bank))


def identity(entry, english, pos, classifications, usage):
    # Avoid moving a translation between Japanese entries or distinct domain/usage labels.
    fields = (entry, english, pos, classifications, usage)
    data = json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def key_for(row, sense, pos):
    return identity(row[6], glosses(sense), pos, tags(sense), notes(sense))


def add_translation(sense, translation):
    children = list(nodes(sense))
    # A sense can have both a literal gloss and a separate explanation.
    # Their joint translation follows the last English definition in reading order.
    anchors = [n for n in children if kind(n) in ("glossary", "info-gloss-content")]
    if not anchors:
        raise ValueError("Expected an English definition")
    for parent in children:
        content = parent.get("content")
        items = content if isinstance(content, list) else [content]
        for i, node in enumerate(items):
            if node is anchors[-1]:
                items.insert(
                    i + 1,
                    {
                        "tag": "div",
                        "lang": "ru",
                        "data": {"content": "russian-translation"},
                        "content": translation,
                    },
                )
                parent["content"] = items
                return
    raise ValueError("Definition has no parent")


def jsonline(row):
    return json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
