"""Normal test runs cannot reach the network.

``tests/conftest.py`` blocks outbound socket connections for every test
not marked ``live``, so a test that silently depends on a live service
fails offline CI instead of passing by luck.
"""

from __future__ import annotations

import socket

import pytest

from tests.network_guard import NetworkBlockedError

# TEST-NET-1 (RFC 5737): reserved for documentation, never routed.
UNROUTABLE = ("192.0.2.1", 80)


def test_outbound_connection_is_blocked():
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock,
        pytest.raises(NetworkBlockedError, match="192.0.2.1"),
    ):
        sock.connect(UNROUTABLE)


def test_outbound_connect_ex_is_blocked():
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock,
        pytest.raises(NetworkBlockedError),
    ):
        sock.connect_ex(UNROUTABLE)


def test_loopback_connection_is_allowed():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        with socket.create_connection(server.getsockname(), timeout=1):
            pass


@pytest.mark.live
def test_live_tests_run_only_with_run_live_flag(request):
    """Skipped unless pytest runs with ``--run-live``; fails if it runs without."""
    assert request.config.getoption("--run-live")
