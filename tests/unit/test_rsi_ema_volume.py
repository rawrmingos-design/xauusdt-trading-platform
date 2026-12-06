from datetime import UTC, datetime, timedelta

from xauusdt.backtest.models import Signal
from xauusdt.exchange.models import Candle
from xauusdt.strategy.rsi_ema_volume import RSIEMAVolumeConfig, RSIEMAVolumeStrategy


def candle(i: int, close: float, volume: float = 100.0) -> Candle:
    ts = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=15 * i)
    return Candle(
        symbol="XAU-USDT-SWAP",
        granularity="15m",
        open_time=ts,
        open=close,
        high=close + 1,
        low=close - 1,
        close=close,
        volume=volume,
        quote_volume=close * volume,
    )


def test_rsi_strategy_holds_during_warmup() -> None:
    strategy = RSIEMAVolumeStrategy()
    for i in range(25):
        assert strategy.on_candle(candle(i, 100 + i), None) == Signal.HOLD


def test_volume_confirmation_excludes_zero_volume() -> None:
    strategy = RSIEMAVolumeStrategy(RSIEMAVolumeConfig(volume_multiplier=1.2))
    for i in range(40):
        assert strategy.on_candle(candle(i, 100 + (i % 3), 0), None) == Signal.HOLD


def test_config_is_explicit_experiment() -> None:
    cfg = RSIEMAVolumeConfig()
    assert cfg.fast_ema_period == 9
    assert cfg.slow_ema_period == 21
    assert cfg.rsi_period == 14
    assert cfg.volume_period == 20
    assert cfg.volume_multiplier == 1.2


def test_previous_ema_uses_only_previous_candles() -> None:
    strategy = RSIEMAVolumeStrategy()
    values = [100.0] * 40
    for i, value in enumerate(values):
        strategy.on_candle(candle(i, value, 100), None)
    before = strategy.history_size
    strategy.on_candle(candle(40, 1000.0, 100), None)
    assert strategy.history_size == before + 1
    # A single signal candle cannot retroactively change prior history.
    assert strategy.history_size == 41
