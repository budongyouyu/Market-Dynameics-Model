# Market Dynamics Framework

一个面向多市场（A 股优先、美股兼容）的市场动力学研究框架方案。

目标不是预设某一种定价理论，而是提供一套**可插拔、可复现、可实测**的底座：
把市场状态标准化，把特征做成插件，把模型做成插件，把预测接到模拟盘 testbench 上。

## 快速查看

直接用浏览器打开：

```text
G:\Project\market-dynamics-framework\index.html
```

页面是纯静态 HTML，无外部依赖；所有文案、卡片、架构图都在 HTML 内，可直接修改。

## 目录

```text
market-dynamics-framework/
├─ index.html                 # 架构说明页（主入口）
├─ README.md                  # 本文件
├─ docs/
│  ├─ architecture.md         # 分层、数据流、时间正确性
│  ├─ interfaces.md           # 数据契约与插件协议
│  └─ roadmap.md              # 分阶段落地建议
├─ config/
│  └─ markets.example.yaml    # A 股 / 美股规则配置示例
├─ src/
│  └─ interfaces.py           # Python Protocol 骨架
└─ examples/
   ├─ feature_momentum.py     # 特征插件示例
   └─ model_baseline.py       # 模型插件示例
```

## 设计原则

1. **状态优先**：先把行情/基本面/事件标准化成 `MarketState`，再谈特征和模型。
2. **契约稳定，实现可变**：层与层之间只依赖 Protocol；换数据源、换模型、换券商不改主流程。
3. **离线/在线同源**：同一份特征定义、同一套规则、同一个模型版本，避免回测和模拟盘两套结果。
4. **Point-in-Time**：财报、公告、宏观数据按“当时可得”对齐，杜绝未来函数。
5. **市场规则外置**：T+1、涨跌停、手数、费用由 `MarketRules` / `FeeModel` 裁决，策略不写死。
6. **模拟盘即接口**：`Broker` 可替换为 PaperBroker 或真实券商适配器。

## 如何扩展

### 加一个特征

实现 `Feature`：

```python
class MyFeature:
    name = "my_feature"
    version = "0.1"
    inputs = ("close", "volume")

    def compute(self, ctx):
        ...
```

在特征注册表登记后，离线回放和在线推理都会自动调用它。

### 加一个模型

实现 `MarketModel` 的 `fit / predict / save / load`，输出 `Prediction`（目标、时间尺度、不确定度），不要直接输出买卖指令。

### 加一个市场

新增一个 `MarketRules` + `TradingCalendar` + `DataAdapter` 组合；如果费用结构不同，再加一个 `FeeModel`。策略层无需修改。

## 第一版建议

先做一条最小闭环：

```text
A 股日线 → 复权/日历 → 3 个特征 → 一个 baseline 模型 → 向量化回测 → PaperBroker
```

跑通后再加：分钟线、美股适配器、事件驱动撮合、实时模拟。

详细顺序见 `docs/roadmap.md`。

## 免责声明

本框架用于研究与模拟，不构成投资建议。
数据抓取与使用请遵守数据源授权、交易所规则和所在地法律法规；不要抓取或转发行情数据到未授权场景。
