"""Ask the user to approve destructive actions through MCP elicitation.

The server calls `request` around each tool call and the registry calls `tool`, so that
`approve` (called by the write gate) knows what is being run and which client is asking.
Without a client that can show a prompt the action is refused, unless
VPC_MCP_UNPROMPTED_DESTRUCTIVE=allow is set.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Dict, Iterator, Optional

from mcp.types import (
    ClientCapabilities,
    ElicitationCapability,
    ElicitRequest,
    ElicitRequestFormParams,
    ElicitResult,
    FormElicitationCapability,
    InputRequiredResult,
    Tool,
)

from . import redact

OVERRIDE_ENV_VAR = "VPC_MCP_UNPROMPTED_DESTRUCTIVE"

# First protocol version where the server returns the question instead of sending a request.
_INPUT_REQUIRED_VERSION = "2026-07-28"
_ANSWER_KEY = "approval"
_STATE_TTL_SECONDS = 600
_STATE_KEY = secrets.token_bytes(32)
# Nonces of answered prompts, with their expiry: an approval runs its action once.
_USED: Dict[str, float] = {}
_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"approve": {"type": "boolean", "title": "Approve this action"}},
    "required": ["approve"],
}

_REQUEST: ContextVar[Optional[tuple]] = ContextVar("vpc_mcp_request", default=None)
_TOOL: ContextVar[Optional[tuple]] = ContextVar("vpc_mcp_tool", default=None)


class InputNeeded(Exception):
    """The client has to ask the user and call the tool again."""

    def __init__(self, result: InputRequiredResult):
        super().__init__("Waiting for the user's approval")
        self.result = result


class Declined(Exception):
    """The user did not approve the action."""


@contextmanager
def request(context: Any, params: Any) -> Iterator[None]:
    token = _REQUEST.set((context, params))
    try:
        yield
    finally:
        _REQUEST.reset(token)


@contextmanager
def tool(definition: Tool, arguments: Dict[str, Any]) -> Iterator[None]:
    token = _TOOL.set((definition, arguments))
    try:
        yield
    finally:
        _TOOL.reset(token)


def _digest(*parts: Any) -> str:
    """Keyed, so the state sent to the client cannot be used to guess a pre-shared key."""
    return _sign(json.dumps(parts, sort_keys=True, default=str).encode())


def _stable(plan: Any) -> Any:
    """The plan without fields that change on their own, which must not invalidate an approval."""
    if isinstance(plan, dict):
        return {k: _stable(v) for k, v in plan.items() if not k.endswith("status")}
    if isinstance(plan, list):
        return [_stable(v) for v in plan]
    return plan


def _effect(description: str) -> str:
    """The tool description without the instructions meant for the model."""
    return re.sub(r"\s*:?\s*[Rr]equires confirm=true[^.]*\.", ".", description).replace("..", ".")


def _sign(payload: bytes) -> str:
    return hmac.new(_STATE_KEY, payload, hashlib.sha256).hexdigest()


def _new_state(digest: str) -> str:
    payload = json.dumps({
        "call": digest, "nonce": secrets.token_hex(16), "expires": time.time() + _STATE_TTL_SECONDS}).encode()
    return f"{base64.urlsafe_b64encode(payload).decode()}.{_sign(payload)}"


def _consume_state(state: Optional[str], digest: str) -> bool:
    """True once for a state this server issued for this call and plan."""
    try:
        encoded, signature = (state or "").split(".")
        payload = base64.urlsafe_b64decode(encoded)
        if not hmac.compare_digest(signature, _sign(payload)):
            return False
        data = json.loads(payload)
    except ValueError:
        return False
    now = time.time()
    for nonce in [n for n, expires in _USED.items() if expires <= now]:
        del _USED[nonce]
    if data["call"] != digest or data["expires"] <= now or data["nonce"] in _USED:
        return False
    _USED[data["nonce"]] = data["expires"]
    return True


def _unprompted(reason: str) -> str:
    if os.environ.get(OVERRIDE_ENV_VAR, "").strip().lower() == "allow":
        return f"No prompt was shown to the user ({OVERRIDE_ENV_VAR}=allow)."
    raise ValueError(
        f"Refused: this action needs the user's approval and {reason}. Nothing was changed. "
        f"Set {OVERRIDE_ENV_VAR}=allow on the server to rely on confirm=true alone.")


def _client_name(context: Any) -> str:
    params = context.session.client_params
    info = params.client_info if params else None
    return f"{info.name} {info.version}" if info else "unknown client"


async def approve(plan: Dict[str, Any], required: Optional[bool] = None) -> Optional[str]:
    """Return once the action may run.

    `required` defaults to the running tool's destructive annotation. Returns a note when
    the action runs without a prompt, otherwise None. Raises Declined, InputNeeded or
    ValueError (no way to ask).
    """
    current = _TOOL.get()
    if current is None:
        raise ValueError("approve() called outside a tool call")
    definition, arguments = current
    if required is None:
        required = bool(definition.annotations.destructive_hint)
    if not required:
        return None

    active = _REQUEST.get()
    if active is None:
        return _unprompted("there is no client to ask")
    context, params = active
    capability = ClientCapabilities(elicitation=ElicitationCapability(form=FormElicitationCapability()))
    if not context.session.check_client_capability(capability):
        return _unprompted(
            f"{_client_name(context)} (protocol {context.protocol_version}) cannot show prompts")

    message = (f"Approve {definition.name}? {_effect(definition.description)}\n"
               f"{json.dumps(redact.mask(plan), indent=2, default=str)}")
    if context.protocol_version >= _INPUT_REQUIRED_VERSION:
        digest = _digest(definition.name, arguments, _stable(plan))
        answer = (params.input_responses or {}).get(_ANSWER_KEY)
        if not isinstance(answer, ElicitResult) or not _consume_state(params.request_state, digest):
            question = ElicitRequest(params=ElicitRequestFormParams(message=message, requested_schema=_SCHEMA))
            raise InputNeeded(InputRequiredResult(
                input_requests={_ANSWER_KEY: question}, request_state=_new_state(digest)))
    else:
        answer = await context.session.elicit_form(message, _SCHEMA, related_request_id=context.request_id)

    if answer.action != "accept" or (answer.content or {}).get("approve") is not True:
        raise Declined()
    return None
