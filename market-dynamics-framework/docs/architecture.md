# 架构细节

## 1. 分层

```text
数据源
  ↓  DataAdapter（每个市场/源一个）
原始层 raw（不可变）
  ↓  Normalizer / EntityMaster / Calendar
标准化市场状态 MarketState
  ↓  FeatureRegistry + DAG
特征平面 FeatureFrame
  ↓  ModelRegistry
模型平面 Prediction
  ↓  Strategy + Portfolio + Risk + MarketRules
订单意图 OrderIntent
  ↓  Broker / Simulator
成交 Fill → 账本 Ledger → 指标 Metrics
```

每一层只依赖下一层的**协议**，不依赖具体实现。

## 2. 核心对象

| 对象 | 责任 |
|---|---|
| `Instrument` | 统一标的：代码、市场、货币、手数、上市/退市、行业 |
| `Bar` | OHLCV + 复权因子 + 频率 + 时间戳 |
| `Quote` | 盘口/成交（L1/L2） |
| `MarketState` | 某一时刻所有标的的可计算状态 |
| `FeatureFrame` | 特征名 → 时间序列/横截面矩阵 |
| `Prediction` | 目标、horizon、点预测/分布、置信度 |
| `OrderIntent` | 策略输出：标的、方向、目标权重/数量 |
| `Order` / `Fill` | 订单生命周期与成交 |
| `MarketRules` | T+1、涨跌停、手数、停牌、做空限制 |
| `FeeModel` | 佣金、印花税、过户费、SEC/TAF |
| `Broker` | 提交/撤销/成交回报；PaperBroker 与实盘同接口 |

## 3. 时间正确性

- 所有事件带 UTC 时间戳 + 市场本地时间；
- 行情按 `ts_event` 排序，处理乱序与重复；
- 基本面/公告用 `ts_available`（而不是报告期）做 PIT 对齐；
- 回测只允许使用 `ts_available <= 当前决策时间` 的数据；
- 交易日历决定“是否可交易”，而不是简单按自然日切分。

## 4. 离线 / 在线同源

```text
           ┌─ 离线：历史数据 → 特征 → 训练/回测
同一契约 ──┤
           └─ 在线：实时流 → 同一特征实现 → 同一模型版本 → 模拟盘
```

要求：

- 特征实现只有一份，输入通过 `FeatureContext` 注入；
- 特征版本、模型版本写进预测记录；
- 回放与实时都走同一个 `FeatureRegistry` 和 `MarketRules`；
- 任何一次模拟盘结果都能复现到“数据快照 + 配置 + 代码版本”。

## 5. 市场规则抽象

```python
class MarketRules(Protocol):
    def can_buy(self, order, state) -> bool: ...
    def can_sell(self, order, state) -> bool: ...
    def lot_size(self, symbol) -> int: ...
    def price_limits(self, symbol) -> tuple[float, float] | None: ...
    def is_tradable(self, symbol, ts) -> bool: ...
```

A 股与美股只替换实现，不修改策略。

## 6. 模拟盘事件循环

```text
for event in merge(market_data, orders, fills, timers):
    state = state.apply(event)
    if event is market_data and decision_time(state):
        intents = strategy.on_event(event, ctx)
        for intent in intents:
            order = risk.adjust(intent, state)
            if rules.allow(order, state):
                broker.submit(order)
    if event is fill:
        ledger.apply(fill)
```

关键点：

- 事件按时间排序，同一时间戳内先处理行情再处理订单；
- 撮合模式可配置：`next_open` / `next_close` / `vwap` / `ideal`；
- 滑点、手续费、冲击成本可分别开关，便于做敏感性分析；
- 账本区分“持仓”和“可用数量”，T+1 市场卖出时用可用数量。

## 7. 存储

| 层 | 格式 | 说明 |
|---|---|---|
| raw | JSONL / Parquet，按 source/date 分区 | 不可变，保留原始响应 |
| normalized | Parquet，按 market/freq/date 分区 | 可重放 |
| features | Parquet / 特征库 | 带 feature version |
| predictions | Parquet / SQLite | 记录模型版本与输入快照 |
| sim results | Parquet + JSON metrics | 可对比、可归档 |

小规模研究用 DuckDB 直接查 Parquet；数据量上来再引入 ClickHouse/TimescaleDB。

## 8. 质量与监控

- 数据：缺失率、重复率、跳变、延迟、跨源差异；
- 特征：分布漂移、覆盖率、NaN 比例；
- 模型：预测偏差、校准、regime 稳定性；
- 模拟盘：成交率、滑点、换手、回撤、暴露；
- 所有告警带上下文：market、symbol、时间窗、版本。
