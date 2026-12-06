"""Example feature plugin: 20-day momentum.

Drop this file into src/features/ and register it with the feature registry.
The registry reads `name`, `version`, `inputs`, and calls `compute(ctx)`.
"""

from __future__ import annotations

from src.interfaces import FeatureContext


class Momentum20D:
    name = "ret_20d"
    version = "0.1"
    inputs = ("close",)

    def compute(self, ctx: FeatureContext) -> dict[str, float]:
        out: dict[str, float] = {}
        for symbol, bars in ctx.bars.items():
            if len(bars) < 21:
                continue
            last = bars[-1].close
            prev = bars[-21].close
            if prev != 0:
                out[symbol] = last / prev - 1.0
        return out
