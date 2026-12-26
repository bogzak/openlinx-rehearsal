"""Generate Crawl ids from the UTC start time and four random characters."""

import re
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from openlinx.workspace.names import storage_label

# Crockford-style: no i, l, o or u, so an id read aloud or copied by hand stays unambiguous.
SUFFIX_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
SUFFIX_LENGTH = 4
CRAWL_FILE_SUFFIX = ".sqlite"
_CRAWL_ID = re.compile(rf"[0-9]{{8}}-[0-9]{{6}}-[{SUFFIX_ALPHABET}]{{{SUFFIX_LENGTH}}}")

_FILE_STEM = re.compile(rf"(?:(.+)-)?({_CRAWL_ID.pattern})")


type Choice = Callable[[Sequence[str]], str]


def is_crawl_id(text: str) -> bool:
    return _CRAWL_ID.fullmatch(text) is not None


def crawl_path(crawls_dir: Path, crawl_id: str, label: str) -> Path:
    if not storage_label(label):
        raise TypeError("A Crawl filename needs a safe label.")
    return crawls_dir / f"{label}-{crawl_id}{CRAWL_FILE_SUFFIX}"


def filename_id(name: str) -> str | None:
    if not name.endswith(CRAWL_FILE_SUFFIX):
        return None
    match = _FILE_STEM.fullmatch(name.removesuffix(CRAWL_FILE_SUFFIX))
    if match is None:
        return None
    label, crawl_id = match.groups()
    return crawl_id if label is None or storage_label(label) else None


def start_second(crawl_id: str) -> str:
    return crawl_id.rsplit("-", 1)[0]


def format_start_second(started_at: datetime) -> str:
    return f"{started_at.astimezone(UTC):%Y%m%d-%H%M%S}"


def new_crawl_id(started_at: datetime, choice: Choice) -> str:
    suffix = "".join(choice(SUFFIX_ALPHABET) for _ in range(SUFFIX_LENGTH))
    return f"{format_start_second(started_at)}-{suffix}"


def crawl_log_path(file: Path, crawl_id: str) -> Path:
    return file.with_name(f"{crawl_id}.log")
