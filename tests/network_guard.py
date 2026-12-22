"""Helpers for the offline-by-default network guard in ``tests/conftest.py``.

Kept in an importable module (not the conftest) so tests and the conftest
share one ``NetworkBlockedError`` class.
"""

from __future__ import annotations

import ipaddress
import socket


class NetworkBlockedError(RuntimeError):
    """Raised when a test not marked ``live`` opens an outbound connection."""


def is_local(family: int, address: object) -> bool:
    """True for Unix sockets and loopback addresses, which stay allowed."""
    if family == getattr(socket, "AF_UNIX", None):
        return True
    host = address[0] if isinstance(address, tuple) else address
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
