# 接口与数据契约

## 1. 标识与时间

- `market`：`CN` / `US`（可扩展）；
- `symbol`：统一格式，如 `600519.SH`、`AAPL.US`；
- `ts_event`：事件发生时间（UTC）；
- `ts_available`：该信息对策略可见的时间（UTC），用于 PIT；
- `freq`：`1d` / `1m` / `5m` / `tick`。

## 2. 数据对象

```python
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
    amount: float | None
    adj_factor: float = 1.0
    source: str = ""

@dataclass(frozen=True)
class Prediction:
    model: str
    version: str
    target: str          # return / vol / regime / rank
    horizon: str         # 1d / 5d / 1m
    ts: datetime
    value: float | dict
    uncertainty: float | None = None
    meta: dict | None = None
```

## 3. 插件协议

```python
class DataAdapter(Protocol):
    market: str
    def history(self, symbols, start, end, freq) -> Iterable[Bar]: ...
    def stream(self, symbols) -> Iterable[Event]: ...
    def reference(self) -> ReferenceData: ...

class Feature(Protocol):
    name: str
    version: str
    inputs: tuple[str, ...]
    def compute(self, ctx: FeatureContext) -> FeatureFrame: ...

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
    def on_event(self, event: Event, ctx: StrategyContext) -> list[OrderIntent]: ...

class Broker(Protocol):
    def submit(self, order: Order) -> OrderId: ...
    def cancel(self, order_id: OrderId) -> None: ...
    def fills(self) -> Iterable[Fill]: ...
```

## 4. 注册表约定

- 每个插件有 `name` + `version`；
- 注册表按名字查找，按版本锁定；
- 一次实验记录：`data_snapshot_id`、`feature_versions`、`model_version`、`config_hash`；
- 不允许“同名覆盖”，新版本必须换版本号；
- 依赖通过 `inputs` 声明，注册表负责拓扑排序与循环检测。

## 5. 配置示例

```yaml
market: CN
universe:
  type: index
  name: CSI300
features:
  - name: ret_1d
    version: "1.0"
  - name: realized_vol_20d
    version: "1.0"
model:
  name: ridge_return
  version: "0.1"
  horizon: 1d
sim:
  start: "2024-01-01"
  end: "2025-12-31"
  fill: next_open
  slippage_bps: 5
```

## 6. 扩展检查清单

新增一个特征前：

- [ ] 输入是否都能在决策时点前获得？
- [ ] 是否声明了 `version`？
- [ ] 离线/在线是否共用同一实现？
- [ ] 是否处理了停牌、缺失、除权？
- [ ] 是否在多个市场上有意义，还是需要市场门控？

新增一个模型前：

- [ ] 目标与 horizon 是否明确？
- [ ] 是否输出不确定度或置信度？
- [ ] 是否能在 walk-forward 中重训？
- [ ] 是否记录了特征版本与训练窗口？
