"""Helpers for following IBM Cloud list-API pagination."""

from typing import Any, Callable, Dict, Optional
from urllib.parse import parse_qs, urlparse

# Page size used when a list tool is asked for everything (VPC API maximum is 100)
ALL_PAGES_LIMIT = 100


def start_token(response: Dict[str, Any]) -> Optional[str]:
    """Extract the `start` token of the next page from a list response, if any.

    VPC responses carry it in the query string of next.href; Transit Gateway
    responses also provide next.start directly; Resource Controller responses use
    a top-level next_url.
    """
    nxt = response.get('next') or {}
    if nxt.get('start'):
        return nxt['start']
    href = nxt.get('href') or response.get('next_url')
    if not href:
        return None
    return parse_qs(urlparse(href).query).get('start', [None])[0]


def next_start_meta(response: Dict[str, Any]) -> Dict[str, str]:
    """{'next_start': token} when the response has a next page, else {}"""
    token = start_token(response)
    return {'next_start': token} if token else {}


def fetch_all_pages(call: Callable[..., Any], key: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """Call a list API and return its response.

    If `params` has neither 'limit' nor 'start', follow every next page and return the
    first response with all items merged under `key` and 'next' removed. Otherwise
    return the single requested page untouched (its 'next' gives the following token).
    """
    single_page = 'limit' in params or 'start' in params
    params = {'limit': ALL_PAGES_LIMIT, **params}
    response = call(**params).get_result()
    if single_page:
        return response

    items = list(response.get(key, []))
    token = start_token(response)
    while token:
        params['start'] = token
        page = call(**params).get_result()
        items.extend(page.get(key, []))
        token = start_token(page)
    response[key] = items
    response.pop('next', None)
    response.pop('next_url', None)
    return response
