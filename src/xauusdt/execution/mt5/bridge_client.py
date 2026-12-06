"""Bridge client — drop-in for Mt5Client over a local JSON-RPC socket.

Runs in the Linux-native platform venv. Talks to the Wine-hosted bridge
server (deploy/mt5-bridge/bridge_server.py) which owns the MetaTrader5
package + terminal attachment.

Interface mirrors xauusdt.execution.mt5.client.Mt5Client exactly so that
Mt5ExecutionAdapter can use either transport without changes.
"""

from __future__ import annotations

import json
import logging
import socket
import time
from datetime import datetime
from typing import Any

from xauusdt.execution.errors import (
    DisconnectedError,
    InitializeError,
    SymbolUnavailableError,
    VenueUnavailableError,
)
from xauusdt.execution.mt5.config import Mt5Settings

log = logging.getLogger(__name__)

_INIT_RETRIES = 5
_INIT_RETRY_DELAY_S = 2.0


class BridgeTransportError(DisconnectedError):
    """Raised when the bridge socket is unreachable or returns garbage."""


class Mt5BridgeClient:
    """JSON-RPC client matching the Mt5Client facade."""

    def __init__(self, settings: Mt5Settings) -> None:
        self._settings = settings
        self._host = settings.bridge_host
        self._port = settings.bridge_port
        self._initialized = False
        self._conn: socket.socket | None = None

    # ------------------------------------------------------------ transport

    def _request(self, method: str, params: dict[str, Any] | None = None) -> Any:
        """Send one JSON-RPC request; raise BridgeTransportError on failure."""
        payload = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        ).encode("utf-8")
        try:
            sock = socket.create_connection((self._host, self._port), timeout=10)
            sock.sendall(f"{len(payload)}\n".encode("ascii"))
            sock.sendall(payload)
            length_line = sock.recv(64).split(b"\n", 1)[0]
            size = int(length_line)
            data = b""
            while len(data) < size:
                chunk = sock.recv(size - len(data))
                if not chunk:
                    break
                data += chunk
            sock.close()
        except (OSError, ValueError) as exc:
            raise BridgeTransportError(
                f"bridge {self._host}:{self._port} unreachable ({exc})"
            ) from exc
        try:
            resp = json.loads(data.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise BridgeTransportError(f"bridge returned invalid JSON: {exc}") from exc
        if "error" in resp and resp["error"]:
            raise VenueUnavailableError(
                f"bridge method {method} failed: {resp['error'].get('message')}"
            )
        return resp.get("result")

    # ---------------------------------------------------------------- init

    def connect(self) -> None:
        mt5 = self._module() if False else None  # noqa: F841 - kept for parity
        last_err: Exception | None = None
        for attempt in range(1, _INIT_RETRIES + 1):
            try:
                ok = bool(
                    self._request(
                        "initialize",
                        {"path": self._settings.terminal_path or ""},
                    )
                )
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                ok = False
            if ok:
                ai = self._request("account_info")
                if ai is None or int(ai.get("login", 0)) != int(self._settings.login):
                    log.warning(
                        "mt5_account_mismatch configured=%s active=%s",
                        self._settings.login,
                        (ai or {}).get("login"),
                    )
                    last_err = InitializeError(
                        f"MT5 terminal active account {(ai or {}).get('login')} "
                        f"!= configured {self._settings.login}; login the correct "
                        "account in the terminal or fix MT5_LOGIN"
                    )
                    ok = False
                else:
                    self._initialized = True
                    log.info(
                        "mt5_bridge_initialized server=%s login=%d mode=%s",
                        self._settings.server,
                        self._settings.login,
                        self._settings.mode,
                    )
                    return
            last_err = last_err or VenueUnavailableError(
                f"bridge initialize failed (attempt {attempt})"
            )
            if attempt < _INIT_RETRIES:
                time.sleep(_INIT_RETRY_DELAY_S * attempt)
        raise InitializeError(f"MT5 bridge init failed: {last_err}")

    def disconnect(self) -> None:
        if self._initialized:
            try:
                self._request("shutdown")
            except Exception:  # noqa: BLE001
                pass
            self._initialized = False
            log.info("mt5_bridge_disconnected")

    @property
    def connected(self) -> bool:
        if not self._initialized:
            return False
        try:
            return bool(self._request("terminal_info") is not None)
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------ read path

    def _last_error(self) -> str:
        try:
            err = self._request("last_error")
        except Exception:  # noqa: BLE001
            return "unknown"
        if not err:
            return ""
        code, detail = err if isinstance(err, (tuple, list)) else (0, str(err))
        return f"mt5_error={code} {detail}"

    def account_info(self) -> Any:
        info = self._request("account_info")
        if info is None:
            raise DisconnectedError(f"account_info() returned None. {self._last_error()}")
        return _namedtuple_like(info)

    def symbols_all(self) -> list[str]:
        syms = self._request("symbols_get")
        if syms is None:
            raise DisconnectedError(f"symbols_get() returned None. {self._last_error()}")
        return [s.get("name", "") for s in syms if s is not None]

    def symbol_info(self, symbol: str) -> Any:
        info = self._request("symbol_info", {"symbol": symbol})
        if info is None:
            raise SymbolUnavailableError(f"symbol {symbol!r} not found. {self._last_error()}")
        return _namedtuple_like(info)

    def symbol_select(self, symbol: str, enable: bool = True) -> bool:
        try:
            return bool(self._request("symbol_select", {"symbol": symbol, "enable": enable}))
        except Exception:  # noqa: BLE001
            return False

    def tick(self, symbol: str) -> Any:
        tick = self._request("symbol_info_tick", {"symbol": symbol})
        if tick is None:
            raise SymbolUnavailableError(f"no tick for {symbol!r}. {self._last_error()}")
        return _namedtuple_like(tick)

    def positions(self) -> list[Any]:
        pos = self._request("positions_get")
        if pos is None:
            raise DisconnectedError(f"positions_get() returned None. {self._last_error()}")
        return [_namedtuple_like(p) for p in pos]

    def orders(self) -> list[Any]:
        orders = self._request("orders_get")
        if orders is None:
            raise DisconnectedError(f"orders_get() returned None. {self._last_error()}")
        return [_namedtuple_like(o) for o in orders]

    def history(self, *, since: datetime, to: datetime) -> list[Any]:
        deals = self._request(
            "history_deals_get", {"since": since.isoformat(), "to": to.isoformat()}
        )
        if deals is None:
            raise DisconnectedError(f"history_deals_get() returned None. {self._last_error()}")
        return [_namedtuple_like(d) for d in deals]

    # ------------------------------------------------------------ write path

    def order_check(self, request: dict[str, Any]) -> Any:
        return _namedtuple_like(self._request("order_check", {"request": request}))

    def order_send(self, request: dict[str, Any]) -> Any:
        return _namedtuple_like(self._request("order_send", {"request": request}))

    def position_modify(self, *, ticket: int, sl: float, tp: float, symbol: str) -> Any:
        return _namedtuple_like(
            self._request(
                "position_modify",
                {"ticket": ticket, "sl": sl, "tp": tp, "symbol": symbol},
            )
        )

    def deals_by_comment(self, comment: str) -> list[Any]:
        from datetime import UTC, datetime, timedelta

        now = datetime.now(UTC)
        since = now - timedelta(days=1)
        deals = self._request(
            "history_deals_get", {"since": since.isoformat(), "to": now.isoformat()}
        )
        if deals is None:
            raise DisconnectedError(f"history_deals_get() returned None. {self._last_error()}")
        return [_namedtuple_like(d) for d in deals if str(d.get("comment", "") or "") == comment]


def _namedtuple_like(d: dict[str, Any] | None) -> Any:
    """Return a SimpleNamespace-like object with attribute access + _asdict.

    The rest of the codebase accesses results via attribute access
    (e.g. ``info.login``, ``tick.bid``); SimpleNamespace provides that
    and lets mapper.py keep working unchanged.
    """
    if d is None:
        return None
    from types import SimpleNamespace

    ns = SimpleNamespace(**{k: v for k, v in d.items()})
    ns._asdict = lambda: dict(d)
    return ns


# Adapter compatibility: Mt5ExecutionAdapter type-hints Mt5Client but any
# object with the same methods works. Alias for clarity.
Mt5Client = Mt5BridgeClient
