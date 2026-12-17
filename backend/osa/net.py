"""Outbound HTTP client factory.

Hosted containers (Railway) get an IPv6 address for the private network but no public IPv6 route, so a
plain httpx connection to a host with AAAA records fails with "Network is unreachable". Binding the
local side to 0.0.0.0 makes httpx use IPv4 only. Set OSA_IPV4_ONLY=0 to turn this off."""
from __future__ import annotations

import os
from typing import Any

import httpx

IPV4_ONLY = os.environ.get("OSA_IPV4_ONLY", "1") != "0"


def transport(**kw: Any) -> httpx.HTTPTransport:
    if IPV4_ONLY:
        kw.setdefault("local_address", "0.0.0.0")
    return httpx.HTTPTransport(**kw)


def client(**kw: Any) -> httpx.Client:
    """httpx.Client with the IPv4 transport; accepts the usual Client keyword arguments."""
    kw.setdefault("transport", transport())
    return httpx.Client(**kw)
