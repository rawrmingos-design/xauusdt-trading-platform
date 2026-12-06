"""Diagnostic report for the fixed RSI/EMA/volume experiment."""

from __future__ import annotations

import asyncio
from collections import Counter

from xauusdt.backtest.models import BacktestConfig
from xauusdt.backtest.rsi_ema_volume_engine import RSIEMAVolumeBacktestEngine
from xauusdt.exchange.models import Candle
from xauusdt.storage.candle_repository import CandleRepository
from xauusdt.storage.database import get_session, init_db
from xauusdt.strategy.rsi_ema_volume import RSIEMAVolumeStrategy


async def main() -> None:
    await init_db("postgresql+asyncpg://xauusdt:xauusdt@localhost:5432/xauusdt")
    async for session in get_session():
        rows = list(
            await CandleRepository(session).query_by_range("XAU-USDT-SWAP", "15m", limit=100000)
        )
        await session.close()
        break
    candles = [
        Candle(
            symbol="XAU-USDT-SWAP",
            granularity="15m",
            open_time=r.open_time,
            open=float(r.open_price),
            high=float(r.high),
            low=float(r.low),
            close=float(r.close),
            volume=float(r.volume or 0),
            quote_volume=float(r.quote_volume or 0),
        )
        for r in rows
    ]
    result = RSIEMAVolumeBacktestEngine(
        BacktestConfig(
            initial_balance=1000,
            fee_rate=0.0005,
            slippage_bps=2,
            stop_loss_pct=0.01,
            take_profit_pct=0.02,
        ),
        candles,
        RSIEMAVolumeStrategy(),
    ).run()
    trades = result.trades
    for side in ("LONG", "SHORT"):
        group = [t for t in trades if t.side == side]
        print(
            side,
            "N",
            len(group),
            "PNL",
            round(sum(t.gross_pnl for t in group), 4),
            "wins",
            sum(t.gross_pnl > 0 for t in group),
            "losses",
            sum(t.gross_pnl <= 0 for t in group),
            "exits",
            Counter(t.exit_reason for t in group),
        )
    print("ALL_EXITS", Counter(t.exit_reason for t in trades))
    print(
        "FIRST",
        trades[0].entry_candle_time if trades else None,
        "LAST",
        trades[-1].entry_candle_time if trades else None,
    )


if __name__ == "__main__":
    asyncio.run(main())
