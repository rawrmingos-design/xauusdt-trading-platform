#!/usr/bin/env python
"""MT5 bridge server (runs under Windows Python inside Wine).

Exposes the MetaTrader5 Python API over a local JSON-RPC socket so that the
Linux-native platform (harness) can drive the Wine-hosted MT5 terminal
without needing a Linux MetaTrader5 wheel (PyPI no longer ships them).

Design:
  - stdlib only (json, socket, threading) — no pip deps to install
  - one connection per request (stateless, simple) OR keep-alive handled
    by the client; server is thread-per-connection
  - methods mirror Mt5Client's thin facade:
      initialize / shutdown / terminal_info / account_info
      symbols_get / symbol_info / symbol_info_tick / symbol_select
      positions_get / orders_get / history_deals_get
      order_check / order_send / position_modify
      last_error
  - requests: {"jsonrpc":"2.0","id":N,"method":"...","params":{...}}
    responses: {"jsonrpc":"2.0","id":N,"result":...} | {"error":{"code":..,"message":..}}
  - namedtuples from the API are serialized to dicts via a small encoder.

Env:
  MT5_BRIDGE_HOST (default 127.0.0.1)
  MT5_BRIDGE_PORT (default 9317)
  MT5_TERMINAL_PATH (optional; passed to mt5.initialize when set)
"""

from __future__ import annotations

import json
import logging
import os
import socketserver
import threading

# MetaTrader5 is available only inside the Wine runtime.
# ruff: noqa: N813

log = logging.getLogger("mt5bridge")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

HOST = os.environ.get("MT5_BRIDGE_HOST", "127.0.0.1")
PORT = int(os.environ.get("MT5_BRIDGE_PORT", "9317"))


def _to_jsonable(obj):
    """Convert MetaTrader5 namedtuple results into plain JSON-safe dicts."""
    if obj is None:
        return None
    if isinstance(obj, (bool, int, float, str)):
        return obj
    # namedtuple / SimpleNamespace-like: check before tuple because MT5
    # result records are namedtuple subclasses.
    if hasattr(obj, "_asdict"):
        return {k: _to_jsonable(v) for k, v in obj._asdict().items()}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): _to_jsonable(v) for k, v in obj.items()}
    return str(obj)


class Mt5BridgeHandler(socketserver.StreamRequestHandler):
    """One connection = one JSON-RPC request (stateless)."""

    _lock = threading.Lock()  # MetaTrader5 API is not thread-safe

    def handle(self) -> None:  # noqa: D102
        try:
            length = self.rfile.readline().strip()
            if not length:
                return
            size = int(length)
            payload = self.rfile.read(size)
            request = json.loads(payload.decode("utf-8"))
            response = self._dispatch(request)
        except Exception as exc:  # noqa: BLE001 - report all errors back
            response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32603, "message": f"{type(exc).__name__}: {exc}"},
            }
        data = json.dumps(response).encode("utf-8")
        self.wfile.write(f"{len(data)}\n".encode("ascii"))
        self.wfile.write(data)
        self.wfile.flush()

    def _dispatch(self, request: dict) -> dict:
        method = request.get("method", "")
        params = request.get("params", {}) or {}
        rid = request.get("id")
        with self._lock:
            try:
                result = self._call(method, params)
                return {"jsonrpc": "2.0", "id": rid, "result": result}
            except Exception as exc:  # noqa: BLE001
                log.exception("method %s failed", method)
                return {
                    "jsonrpc": "2.0",
                    "id": rid,
                    "error": {
                        "code": -32000,
                        "message": f"{type(exc).__name__}: {exc}",
                    },
                }

    def _call(self, method: str, params: dict):
        import MetaTrader5 as mt5  # lazy, inside Wine python

        if method == "initialize":
            path = params.get("path") or os.environ.get("MT5_TERMINAL_PATH") or None
            if path:
                return mt5.initialize(path=path)
            return mt5.initialize()
        if method == "shutdown":
            mt5.shutdown()
            return True
        if method == "last_error":
            return mt5.last_error()
        if method == "terminal_info":
            return _to_jsonable(mt5.terminal_info())
        if method == "account_info":
            return _to_jsonable(mt5.account_info())
        if method == "symbols_get":
            return _to_jsonable(mt5.symbols_get())
        if method == "symbol_info":
            return _to_jsonable(mt5.symbol_info(params.get("symbol", "")))
        if method == "symbol_info_tick":
            return _to_jsonable(mt5.symbol_info_tick(params.get("symbol", "")))
        if method == "symbol_select":
            return mt5.symbol_select(params.get("symbol", ""), bool(params.get("enable", True)))
        if method == "positions_get":
            return _to_jsonable(mt5.positions_get())
        if method == "orders_get":
            return _to_jsonable(mt5.orders_get())
        if method == "history_deals_get":
            from datetime import datetime

            since = datetime.fromisoformat(params["since"])
            to = datetime.fromisoformat(params["to"])
            return _to_jsonable(mt5.history_deals_get(since, to))
        if method == "order_check":
            return _to_jsonable(mt5.order_check(params.get("request", {})))
        if method == "order_send":
            return _to_jsonable(mt5.order_send(params.get("request", {})))
        if method == "position_modify":
            return _to_jsonable(
                mt5.position_modify(
                    ticket=params.get("ticket"),
                    symbol=params.get("symbol", ""),
                    sl=params.get("sl"),
                    tp=params.get("tp"),
                )
            )
        raise ValueError(f"unknown method {method!r}")


class ThreadingTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    server = ThreadingTCPServer((HOST, PORT), Mt5BridgeHandler)
    log.info("mt5_bridge_listening host=%s port=%d", HOST, PORT)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("mt5_bridge_stopped")


if __name__ == "__main__":
    main()
