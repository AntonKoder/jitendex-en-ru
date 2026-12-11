"""Download the three pinned public data archives into a local cache."""

import argparse
import hashlib
import shutil
from pathlib import Path
from urllib.request import Request, urlopen

from lexicon import SOURCES, verify


def fetch(cache):
    cache.mkdir(exist_ok=True, parents=True)
    for name, (digest, url) in SOURCES.items():
        path = cache / name
        if path.exists():
            verify(path)
            continue
        partial = path.with_suffix(".downloading")
        with (
            urlopen(
                Request(url, headers={"User-Agent": "jitendex-en-ru-build"}), timeout=90
            ) as source,
            partial.open("wb") as dst,
        ):
            shutil.copyfileobj(source, dst)
        with partial.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected download checksum: {name}")
        partial.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    fetch(parser.parse_args().cache)
