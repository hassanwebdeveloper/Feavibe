"""Windows-compatible bridge discovery and resilient bridge launch for cursor-sdk.

On Windows, ``cursor_sdk._bridge._read_discovery`` uses ``selectors`` on a
subprocess stderr pipe. ``select()`` only accepts sockets there, which raises
``[WinError 10038]``. We replace discovery with threaded line reading.

``cursor_bridge_client`` wraps ``Client.launch_bridge`` with a configurable
discovery timeout (SDK default is only 30s) and retries on slow/cold starts.
"""
from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from cursor_sdk import CursorClient, CursorSDKError

from app.core.config import settings

logger = logging.getLogger(__name__)

_PATCHED = False


def _read_discovery_threaded(process, timeout: float) -> dict[str, Any]:
    from cursor_sdk._bridge import parse_discovery_line

    if process.stderr is None:
        raise CursorSDKError("Bridge process stderr is unavailable")

    stderr_lines: list[str] = []
    discovery_holder: dict[str, dict[str, Any]] = {}
    read_error: list[BaseException] = []

    def _reader() -> None:
        try:
            for line in process.stderr:
                stderr_lines.append(line)
                discovery = parse_discovery_line(line)
                if discovery is not None:
                    discovery_holder["discovery"] = dict(discovery)
                    return
        except BaseException as exc:  # noqa: BLE001
            read_error.append(exc)

    thread = threading.Thread(target=_reader, daemon=True)
    thread.start()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if read_error:
            raise read_error[0]
        if "discovery" in discovery_holder:
            return discovery_holder["discovery"]
        exit_code = process.poll()
        if exit_code is not None and "discovery" not in discovery_holder:
            raise CursorSDKError(
                f"Bridge exited before discovery with status {exit_code}: "
                + "".join(stderr_lines)
            )
        time.sleep(0.05)
    tail = "".join(stderr_lines[-20:])
    raise CursorSDKError(
        f"Timed out waiting for bridge discovery after {timeout:.0f}s"
        + (f": {tail}" if tail else "")
    )


def apply_windows_bridge_patch() -> None:
    """Install threaded stderr discovery on Windows (idempotent)."""
    global _PATCHED
    if _PATCHED or sys.platform != "win32":
        return
    import cursor_sdk._bridge as bridge_mod

    bridge_mod._read_discovery = _read_discovery_threaded  # type: ignore[attr-defined]
    _PATCHED = True


def _is_retryable_bridge_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return (
        "bridge discovery" in msg
        or "timed out waiting for bridge" in msg
        or "exited before discovery" in msg
    )


@contextmanager
def cursor_bridge_client(workspace: str) -> Iterator[CursorClient]:
    """Launch the Cursor SDK bridge with discovery timeout and retries."""
    apply_windows_bridge_patch()
    attempts = max(1, int(settings.CURSOR_BRIDGE_RETRIES))
    last_error: BaseException | None = None

    for attempt in range(1, attempts + 1):
        try:
            with CursorClient.launch_bridge(
                workspace=workspace,
                timeout=settings.CURSOR_BRIDGE_TIMEOUT,
                client_timeout=settings.CURSOR_SDK_TIMEOUT,
            ) as client:
                if attempt > 1:
                    logger.info("Cursor bridge launched on attempt %d", attempt)
                yield client
            return
        except CursorSDKError as exc:
            last_error = exc
            if attempt < attempts and _is_retryable_bridge_error(exc):
                delay = min(2 * attempt, 10)
                logger.warning(
                    "Bridge launch attempt %d/%d failed (%s); retrying in %ds",
                    attempt,
                    attempts,
                    exc,
                    delay,
                )
                time.sleep(delay)
                continue
            raise

    if last_error is not None:
        raise last_error
