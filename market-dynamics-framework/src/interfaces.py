"""Core protocols and data contracts for the market dynamics framework.

These are intentionally implementation-free: adapters, features, models,
brokers and strategies depend on these contracts, not on each other.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Protocol, Sequence


# ---------------------------------------------------------------------------
# Basic data objects
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Bar:
    market: str
    symbol: str
    freq: str
    ts_event: datetime
    ts_available: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    amount: float | None = None
    adj_factor: float = 1.0
    source: str = ""


@dataclass(frozen=True)
class Quote:
    market: str
    symbol: str
    ts_event: datetime
    bid: float
    ask: float
    bid_size: float
    ask_size: float
    source: str = ""


@dataclass(frozen=True)
class Prediction:
    model: str
    version: str
    target: str          # return / vol / regime / rank
    horizon: str         # 1d / 5d / 1m
    ts: datetime
    value: float | dict[str, float]
    uncertainty: float | None = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class OrderIntent:
    market: str
    symbol: str
    side: str            # buy / sell
    target_weight: float | None = None
    quantity: float | None = None
    reason: str = ""


@dataclass(frozen=True)
class Order:
    order_id: str
    market: str
    symbol: str
    side: str
    quantity: float
    order_type: str      # market / limit
    limit_price: float | None = None
    ts: datetime | None = None


@dataclass(frozen=True)
class Fill:
    order_id: str
    market: str
    symbol: str
    side: str
    quantity: float
    price: float
    fee: float
    ts: datetime


# ---------------------------------------------------------------------------
# Contexts
# ---------------------------------------------------------------------------

@dataclass
class FeatureContext:
    market: str
    ts: datetime
    bars: dict[str, Sequence[Bar]]
    extras: dict[str, Any] = field(default_factory=dict)


@dataclass
class MarketState:
    market: str
    ts: datetime
    instrument_ids: Sequence[str]
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Dataset:
    """A point-in-time dataset used for fitting or replay."""

    market: str
    start: datetime
    end: datetime
    bars: dict[str, Sequence[Bar]] = field(default_factory=dict)
    features: dict[str, Any] = field(default_factory=dict)
    labels: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Provider protocols
# ---------------------------------------------------------------------------

class DataAdapter(Protocol):
    market: str

    def history(
        self,
        symbols: Sequence[str],
        start: datetime,
        end: datetime,
        freq: str,
    ) -> Iterable[Bar]: ...

    def stream(self, symbols: Sequence[str]) -> Iterable[Any]: ...

    def reference(self) -> dict[str, Any]: ...


class Feature(Protocol):
    name: str
    version: str
    inputs: tuple[str, ...]

    def compute(self, ctx: FeatureContext) -> dict[str, Any]: ...


class MarketModel(Protocol):
    name: str
    version: str
    target: str
    horizon: str

    def fit(self, dataset: Dataset) -> "MarketModel": ...

    def predict(self, state: MarketState) -> Prediction: ...

    def save(self, path: Path) -> None: ...

    def load(self, path: Path) -> "MarketModel": ...


class Strategy(Protocol):
    def on_event(self, event: Any, ctx: Any) -> list[OrderIntent]: ...


class Broker(Protocol):
    def submit(self, order: Order) -> str: ...

    def cancel(self, order_id: str) -> None: ...

    def fills(self) -> Iterable[Fill]: ...


class MarketRules(Protocol):
    def can_buy(self, order: Order, state: MarketState) -> bool: ...

    def can_sell(self, order: Order, state: MarketState) -> bool: ...

    def lot_size(self, symbol: str) -> int: ...

    def price_limits(self, symbol: str) -> tuple[float, float] | None: ...

    def is_tradable(self, symbol: str, ts: datetime) -> bool: ...


class FeeModel(Protocol):
    def fee(self, fill: Fill) -> float: ...
