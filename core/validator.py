"""Strict 4-char extension validator, fast JSON bridge, and SHA-256 integrity. # [ALIFE-T003]"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

try:
    import orjson  # type: ignore
    HAVE_ORJSON = True
except ImportError:
    orjson = None
    HAVE_ORJSON = False


EXT_PATTERN = re.compile(r"^[a-z]{4}$")
CHECKSUM_SUFFIX_RE = re.compile(rb',"checksum":"([0-9a-f]{64})"\}\Z')
CORE_EXTENSIONS = frozenset({"cell", "food", "dung", "pher", "virx", "flor", "seed", "myco", "vent", "plsm"})
INERT_SEED_EXTENSIONS = frozenset({"dfhd", "toxn", "bone", "alga", "nect", "crys", "spor", "biof"})
FOOD_SUBTYPES = (
    "ALGA", "NECT", "CRYS", "SPOR", "BIOF", "HERB", "MYCO", "MINR",
    "PLNK", "THER", "HUMS", "POLL", "CHIT", "SYMB",
)
BIOME_FOOD_POOL: dict[str, tuple[str, ...]] = {
    "RUNG": ("NECT", "POLL", "HUMS", "HERB"),
    "BIEN": ("ALGA", "PLNK", "CHIT", "BIOF"),
    "DAM": ("ALGA", "HUMS", "MYCO", "BIOF"),
    "HANG": ("CRYS", "MINR", "THER", "CHIT"),
    "SAMAC": ("CRYS", "SPOR", "MINR", "POLL"),
    "TUYET": ("SPOR", "THER", "PLNK", "CRYS"),
    "ECOTONE": ("BIOF", "SYMB", "POLL", "PLNK", "MYCO"),
}
BIOME_FOOD_SUBTYPE: dict[str, str] = {
    "RUNG": "NECT",
    "BIEN": "ALGA",
    "DAM": "ALGA",
    "HANG": "CRYS",
    "SAMAC": "CRYS",
    "TUYET": "SPOR",
    "ECOTONE": "BIOF",
}
BIOME_SUBSTRATE_EXT: dict[str, str] = {
    "RUNG": "nect",
    "BIEN": "alga",
    "DAM": "alga",
    "HANG": "crys",
    "SAMAC": "crys",
    "TUYET": "spor",
    "ECOTONE": "biof",
}


class ValidationError(ValueError):
    """Raised when an entity extension or filename violates strict format rules."""


def fast_loads(raw: bytes | str) -> Any:
    """Deserialize JSON using orjson when available, falling back to stdlib json. # [ALIFE-T003]"""
    if HAVE_ORJSON and orjson is not None:
        return orjson.loads(raw)
    if isinstance(raw, bytes):
        return json.loads(raw.decode("utf-8"))
    return json.loads(raw)


def fast_dumps(obj: Any, *, sort_keys: bool = False) -> bytes:
    """Serialize JSON compactly using orjson when available, else stdlib json. # [ALIFE-T003]"""
    if HAVE_ORJSON and orjson is not None:
        opts = orjson.OPT_SORT_KEYS if sort_keys else 0
        return orjson.dumps(obj, option=opts)
    return json.dumps(obj, separators=(",", ":"), sort_keys=sort_keys, ensure_ascii=False).encode("utf-8")


def validate_extension(ext: str) -> str:
    """Enforce lowercase 4-char extension ^[a-z]{4}$ rejecting .vir, .FoOd, .bat. # [ALIFE-T003]"""
    clean = ext[1:] if ext.startswith(".") else ext
    if not EXT_PATTERN.fullmatch(clean):
        raise ValidationError(f"Invalid extension {ext!r}: must match ^[a-z]{{4}}$")
    return clean


def extract_validated_extension(filename: str) -> str:
    """Extract and validate extension from an entity filename. # [ALIFE-T003]"""
    if "." not in filename or filename.count(".") != 1:
        raise ValidationError(f"Filename must have single 4-char extension: {filename!r}")
    stem, ext = filename.split(".", 1)
    if not stem:
        raise ValidationError(f"Empty filename stem: {filename!r}")
    return validate_extension(ext)


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sign_payload(payload: dict[str, Any]) -> bytes:
    """Canonicalize payload without checksum, hash exact body bytes, append trailing checksum. # [ALIFE-T003]"""
    body_obj = {k: v for k, v in payload.items() if k != "checksum"}
    body_bytes = fast_dumps(body_obj, sort_keys=True)
    digest = compute_sha256(body_bytes)
    if body_bytes == b"{}":
        return f'{{"checksum":"{digest}"}}'.encode("utf-8")
    return body_bytes[:-1] + f',"checksum":"{digest}"}}'.encode("utf-8")


def verify_payload_bytes(raw: bytes) -> tuple[bool, dict[str, Any] | None]:
    """Verify exact trailing SHA-256 checksum; catches even 1-byte whitespace tamper. # [ALIFE-T003]"""
    match = CHECKSUM_SUFFIX_RE.search(raw)
    if match is None:
        return False, None
    recorded_hash = match.group(1).decode("ascii")
    body_bytes = raw[: match.start()] + b"}"
    if compute_sha256(body_bytes) != recorded_hash:
        return False, None
    try:
        parsed = fast_loads(raw)
    except Exception:
        return False, None
    if not isinstance(parsed, dict) or parsed.get("checksum") != recorded_hash:
        return False, None
    return True, parsed
