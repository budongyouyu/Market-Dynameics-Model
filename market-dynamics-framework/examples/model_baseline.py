"""Example model plugin: a deliberately simple baseline.

This is a skeleton, not a production model. Replace `fit` / `predict` with
your own market dynamics model while keeping the MarketModel contract.
"""

from __future__ import annotations

from pathlib import Path

from src.interfaces import Dataset, MarketState, Prediction


class MeanReturnModel:
    name = "mean_return"
    version = "0.1"
    target = "return"
    horizon = "1d"

    def __init__(self) -> None:
        self._mean: float = 0.0

    def fit(self, dataset: Dataset) -> "MeanReturnModel":
        values: list[float] = []
        for bars in dataset.bars.values():
            for prev, cur in zip(bars, bars[1:]):
                if prev.close:
                    values.append(cur.close / prev.close - 1.0)
        self._mean = sum(values) / len(values) if values else 0.0
        return self

    def predict(self, state: MarketState) -> Prediction:
        return Prediction(
            model=self.name,
            version=self.version,
            target=self.target,
            horizon=self.horizon,
            ts=state.ts,
            value=self._mean,
            uncertainty=None,
        )

    def save(self, path: Path) -> None:
        path.write_text(f"{self._mean}\n", encoding="utf-8")

    def load(self, path: Path) -> "MeanReturnModel":
        self._mean = float(path.read_text(encoding="utf-8").strip() or 0.0)
        return self
