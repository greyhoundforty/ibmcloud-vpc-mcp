"""Keep VPN pre-shared keys out of tool results, prompts and error messages."""

import json
from typing import Any, Dict, List, Optional

MASK = "********"
_SECRET_KEYS = ("psk",)


def mask(value: Any) -> Any:
    """Copy of `value` with every non-empty secret field replaced."""
    if isinstance(value, dict):
        return {k: MASK if k in _SECRET_KEYS and v else mask(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v) for v in value]
    return value


def _spellings(value: Any) -> List[str]:
    """A secret argument as error messages may quote it: raw, repr or JSON escaped."""
    if isinstance(value, list):
        return [s for v in value for s in _spellings(v)]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _spellings(v)]
    text = str(value)
    return [text, repr(text)[1:-1], json.dumps(text)[1:-1], json.dumps(text, ensure_ascii=False)[1:-1]]


def scrub(value: Any, arguments: Optional[Dict[str, Any]]) -> Any:
    """Remove secret argument values that an error (text or structured payload) repeated."""
    if isinstance(value, dict):
        return {k: scrub(v, arguments) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub(v, arguments) for v in value]
    if not isinstance(value, str):
        return value
    for key in _SECRET_KEYS:
        secret = (arguments or {}).get(key)
        if secret:
            for spelling in sorted(_spellings(secret), key=len, reverse=True):
                value = value.replace(spelling, MASK)
    return value
