"""Experimental RSI + EMA + volume strategy.

Research-only variant. Indicators are updated incrementally in O(1) per candle.
Signals use only candles received so far; the current closed candle is the signal bar.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from xauusdt.backtest.models import BacktestPosition, Signal
from xauusdt.backtest.strategies import BaseStrategy
from xauusdt.exchange.models import Candle


@dataclass(frozen=True)
class RSIEMAVolumeConfig:
    rsi_period: int = 14
    fast_ema_period: int = 9
    slow_ema_period: int = 21
    volume_period: int = 20
    volume_multiplier: float = 1.2
    rsi_long_min: float = 50.0
    rsi_long_max: float = 70.0
    rsi_short_min: float = 30.0
    rsi_short_max: float = 50.0
    exit_rsi_long: float = 45.0
    exit_rsi_short: float = 55.0


class RSIEMAVolumeStrategy(BaseStrategy):
    """EMA crossover + RSI range + relative-volume confirmation."""

    def __init__(self, config: RSIEMAVolumeConfig | None = None) -> None:
        self.config = config or RSIEMAVolumeConfig()
        self._candles: list[Candle] = []
        self._fast_ema: float | None = None
        self._slow_ema: float | None = None
        self._prev_fast_ema: float | None = None
        self._prev_slow_ema: float | None = None
        self._avg_gain: float | None = None
        self._avg_loss: float | None = None
        self._rsi_seed_gains: list[float] = []
        self._rsi_seed_losses: list[float] = []
        self._volume_window: deque[float] = deque(maxlen=self.config.volume_period)

    @staticmethod
    def _update_ema(
        previous: float | None, price: float, period: int, seed: list[float]
    ) -> float | None:
        if previous is None:
            seed.append(price)
            if len(seed) < period:
                return None
            return sum(seed) / period
        alpha = 2.0 / (period + 1)
        return (price - previous) * alpha + previous

    def _update_rsi(self, close: float) -> float | None:
        if len(self._candles) < 2:
            return None
        change = close - self._candles[-2].close
        gain = max(change, 0.0)
        loss = max(-change, 0.0)
        period = self.config.rsi_period
        if self._avg_gain is None or self._avg_loss is None:
            self._rsi_seed_gains.append(gain)
            self._rsi_seed_losses.append(loss)
            if len(self._rsi_seed_gains) < period:
                return None
            self._avg_gain = sum(self._rsi_seed_gains) / period
            self._avg_loss = sum(self._rsi_seed_losses) / period
        else:
            self._avg_gain = (self._avg_gain * (period - 1) + gain) / period
            self._avg_loss = (self._avg_loss * (period - 1) + loss) / period
        if self._avg_loss == 0:
            return 100.0
        return 100.0 - (100.0 / (1.0 + self._avg_gain / self._avg_loss))

    def on_candle(self, candle: Candle, position: BacktestPosition | None) -> Signal:
        previous_fast = self._fast_ema
        previous_slow = self._slow_ema
        self._prev_fast_ema = previous_fast
        self._prev_slow_ema = previous_slow
        fast_seed: list[float] = []
        slow_seed: list[float] = []
        if self._fast_ema is None:
            fast_seed = [item.close for item in self._candles[-(self.config.fast_ema_period - 1) :]]
        if self._slow_ema is None:
            slow_seed = [item.close for item in self._candles[-(self.config.slow_ema_period - 1) :]]
        self._candles.append(candle)
        self._fast_ema = self._update_ema(
            self._fast_ema, candle.close, self.config.fast_ema_period, fast_seed
        )
        self._slow_ema = self._update_ema(
            self._slow_ema, candle.close, self.config.slow_ema_period, slow_seed
        )
        rsi = self._update_rsi(candle.close)
        prior_volumes = list(self._volume_window)
        volume_sma = sum(prior_volumes) / len(prior_volumes) if prior_volumes else 0.0
        volume_confirmed = (
            len(prior_volumes) >= self.config.volume_period
            and volume_sma > 0
            and candle.volume >= volume_sma * self.config.volume_multiplier
        )
        self._volume_window.append(candle.volume)
        if self._fast_ema is None or self._slow_ema is None or rsi is None:
            return Signal.HOLD
        bullish_cross = (
            previous_fast is not None
            and previous_slow is not None
            and previous_fast <= previous_slow
            and self._fast_ema > self._slow_ema
        )
        bearish_cross = (
            previous_fast is not None
            and previous_slow is not None
            and previous_fast >= previous_slow
            and self._fast_ema < self._slow_ema
        )
        cfg = self.config
        if position is None:
            if bullish_cross and cfg.rsi_long_min <= rsi <= cfg.rsi_long_max and volume_confirmed:
                return Signal.BUY
            if bearish_cross and cfg.rsi_short_min <= rsi <= cfg.rsi_short_max and volume_confirmed:
                return Signal.SELL
        elif position.side.value == "LONG" and (
            self._fast_ema < self._slow_ema or rsi < cfg.exit_rsi_long
        ):
            return Signal.SELL
        elif position.side.value == "SHORT" and (
            self._fast_ema > self._slow_ema or rsi > cfg.exit_rsi_short
        ):
            return Signal.BUY
        return Signal.HOLD

    def to_dict(self) -> dict[str, object]:
        return {key: getattr(self.config, key) for key in self.config.__dataclass_fields__}

    @property
    def history_size(self) -> int:
        return len(self._candles)
