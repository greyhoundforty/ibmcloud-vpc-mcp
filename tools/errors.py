"""Structured error reporting for tool calls."""

import json
from typing import Any, Dict

from ibm_cloud_sdk_core import ApiException


class ToolExecutionError(Exception):
    """Raised by the server so the MCP SDK reports the call as failed (isError=true).

    The exception message is the JSON produced by `error_payload`.
    """


def error_payload(exc: Exception) -> Dict[str, Any]:
    """Describe `exc` as a JSON-serialisable dict: {'type', 'message', ...}.

    IBM Cloud API errors also carry 'status_code', 'errors' (code/message/more_info
    from the response body), and 'trace' / 'transaction_id' for support requests.
    """
    if isinstance(exc, ApiException):
        payload: Dict[str, Any] = {
            'type': 'api_error',
            'status_code': exc.status_code,
            'message': exc.message or str(exc),
        }
        if exc.global_transaction_id:
            payload['transaction_id'] = exc.global_transaction_id
        body = _response_body(exc)
        errors = body.get('errors')
        if isinstance(errors, list) and errors:
            payload['errors'] = [
                {k: e[k] for k in ('code', 'message', 'more_info') if isinstance(e, dict) and k in e}
                for e in errors
            ]
        if body.get('trace'):
            payload['trace'] = body['trace']
        return payload

    if isinstance(exc, KeyError):
        return {'type': 'invalid_arguments', 'message': f"Missing required argument: {exc.args[0]}"}

    if isinstance(exc, ValueError):
        return {'type': 'invalid_request', 'message': str(exc)}

    return {'type': 'internal_error', 'message': f"{type(exc).__name__}: {exc}"}


def format_error(exc: Exception) -> str:
    """JSON text of {'error': error_payload(exc)}"""
    return json.dumps({'error': error_payload(exc)}, indent=2)


def _response_body(exc: ApiException) -> Dict[str, Any]:
    response = exc.http_response
    if response is None:
        return {}
    try:
        body = response.json()
    except Exception:
        return {}
    return body if isinstance(body, dict) else {}
