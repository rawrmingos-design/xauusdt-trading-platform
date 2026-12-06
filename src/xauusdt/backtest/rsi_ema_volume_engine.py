"""Backtest adapter for the experimental RSI/EMA/volume strategy."""

from __future__ import annotations

from xauusdt.backtest.engine import BacktestEngine
from xauusdt.backtest.models import Signal
from xauusdt.exchange.models import Candle
from xauusdt.strategy.rsi_ema_volume import RSIEMAVolumeStrategy


class RSIEMAVolumeBacktestEngine(BacktestEngine):
    def __init__(
        self, config: object, candles: list[Candle], strategy: RSIEMAVolumeStrategy
    ) -> None:
        super().__init__(config, candles)  # type: ignore[arg-type]
        self._strategy = strategy

    def _on_candle(self, candle: Candle, index: int) -> Signal:
        return self._strategy.on_candle(candle, self._position)
