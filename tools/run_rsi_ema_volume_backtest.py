"""Run the RSI/EMA/volume research variant on stored frozen candles."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from xauusdt.backtest.models import BacktestConfig
from xauusdt.backtest.rsi_ema_volume_engine import RSIEMAVolumeBacktestEngine
from xauusdt.exchange.models import Candle
from xauusdt.storage.candle_repository import CandleRepository
from xauusdt.storage.database import get_session, init_db
from xauusdt.strategy.rsi_ema_volume import RSIEMAVolumeStrategy

DB_URL = "postgresql+asyncpg://xauusdt:xauusdt@localhost:5432/xauusdt"
SYMBOL = "XAU-USDT-SWAP"
GRANULARITY = "15m"


async def main() -> None:
    await init_db(DB_URL)
    rows = []
    async for session in get_session():
        rows = list(
            await CandleRepository(session).query_by_range(SYMBOL, GRANULARITY, limit=100000)
        )
        await session.close()
        break
    candles = [
        Candle(
            symbol=SYMBOL,
            granularity=GRANULARITY,
            open_time=row.open_time,
            open=float(row.open_price),
            high=float(row.high),
            low=float(row.low),
            close=float(row.close),
            volume=float(row.volume or 0),
            quote_volume=float(row.quote_volume or 0),
        )
        for row in rows
    ]
    if not candles:
        raise SystemExit("No candles found")
    config = BacktestConfig(
        initial_balance=1000.0,
        fee_rate=0.0005,
        slippage_bps=2.0,
        stop_loss_pct=0.01,
        take_profit_pct=0.02,
    )
    strategy = RSIEMAVolumeStrategy()
    result = RSIEMAVolumeBacktestEngine(config, candles, strategy).run()
    metrics = result.metrics
    report = {
        "variant": "rsi_ema_volume_experimental",
        "data": {
            "symbol": SYMBOL,
            "granularity": GRANULARITY,
            "candles": len(candles),
            "start": candles[0].open_time,
            "end": candles[-1].open_time,
        },
        "config": {"backtest": config.to_dict(), "strategy": strategy.to_dict()},
        "metrics": {
            "trades": metrics.total_trades,
            "wins": metrics.win_trades,
            "losses": metrics.loss_trades,
            "win_rate": metrics.win_rate,
            "net_pnl": metrics.net_pnl,
            "final_balance": metrics.final_balance,
            "profit_factor": metrics.profit_factor,
            "max_drawdown_pct": metrics.max_drawdown_pct,
            "expectancy": metrics.expectancy,
        },
        "disclaimer": "Experimental only; no promotion or live-trading claim.",
    }
    path = Path("docs/reports") / f"rsi_ema_volume_{datetime.now(UTC):%Y%m%d_%H%M%S}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    print(f"REPORT: {path}")


if __name__ == "__main__":
    asyncio.run(main())
