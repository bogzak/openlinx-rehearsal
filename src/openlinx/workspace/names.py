"""Derive portable Workspace and Crawl labels from the first Seed."""

import re
from hashlib import sha256
from ipaddress import IPv6Address
from urllib.parse import urlsplit

from openlinx.crawl.urls import InvalidUrl, parse_seed
from openlinx.output.codes import INVALID_VALUE
from openlinx.output.diagnostics import OpenLinxError

_NAME = re.compile(r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?")
_GENERATED = re.compile(r"ipv6~[a-f0-9.-]{2,39}|host~[a-z0-9._-]{0,40}-[a-f0-9]{16}")
_DEVICE = re.compile(r"con|prn|aux|nul|(?:com|lpt)[1-9]")


def _portable_name(name: str) -> bool:
    return (
        _NAME.fullmatch(name) is not None
        and ".." not in name
        and _DEVICE.fullmatch(name.partition(".")[0]) is None
    )


def supplied_name(name: str, flag: str) -> str:
    if not _portable_name(name):
        raise OpenLinxError(
            INVALID_VALUE,
            f"{flag} needs a portable name, not a path or a reserved device name.",
            hint="Use 1 to 64 lowercase ASCII letters or digits. Single dots, hyphens and "
            "underscores are allowed between them.",
        )
    return name


def storage_label(name: str) -> bool:
    if _GENERATED.fullmatch(name) is None:
        return _portable_name(name)
    if not name.startswith("ipv6~"):
        return True
    address = name.removeprefix("ipv6~").replace("-", ":")
    try:
        return str(IPv6Address(address)) == address
    except ValueError:
        return False


def seed_label(seed: str) -> str:
    parsed = parse_seed(seed)
    if isinstance(parsed, InvalidUrl):
        raise TypeError("Naming a Crawl requires a valid first Seed.")
    host = urlsplit(parsed).hostname
    if not host:
        raise TypeError("A normalised Seed has no hostname.")
    host = host.removesuffix(".")
    if _portable_name(host):
        return host
    # Reserve ~ for generated labels so a literal hostname can never alias one.
    if ":" in host and "%" not in host:
        return "ipv6~" + host.replace(":", "-")
    readable = re.sub(r"[^a-z0-9._-]", "-", host[:40])
    digest = sha256(host.encode()).hexdigest()[:16]
    return f"host~{readable}-{digest}"
