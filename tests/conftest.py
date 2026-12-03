"""Shared fixtures and guards: no test may touch the network or spawn a tool."""

from __future__ import annotations

import socket
import subprocess
from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Any attempt to open a real socket fails loudly.

    Without this a forgotten mock can succeed: the call reaches Geofabrik, returns
    real data, and the test passes having observed something other than the thing
    it claims to test.
    """

    def guard(*args: object, **kwargs: object) -> socket.socket:
        msg = 'tests must not open sockets; mock the caller instead'
        raise RuntimeError(msg)

    monkeypatch.setattr(socket, 'socket', guard)
    monkeypatch.setattr(socket, 'create_connection', guard)
    yield


@pytest.fixture(autouse=True)
def _no_subprocess(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The external tools are not installed in CI's test job."""

    def guard(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        msg = 'tests must not spawn processes; test the pure logic instead'
        raise RuntimeError(msg)

    monkeypatch.setattr(subprocess, 'run', guard)
    yield
