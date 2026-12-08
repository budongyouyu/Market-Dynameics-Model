# Market Data Pipeline v0.1

`Market-Dynameics-Model` 下的最小可用数据管道：抓取 A 股市场快照与自选池日线，落原始层/标准化层，生成一份 Markdown 报告。

## 目录

```text
market-data-pipeline/
├─ src/pipeline.py        # 抓取、标准化、清单、报告
├─ data/
│  ├─ raw/<run_id>/       # 原始 JSON，不修改
│  ├─ normalized/         # spot.csv / bars.csv 及按 run 的副本
│  └─ manifest.json       # 本次运行的元数据与文件哈希
├─ reports/
│  ├─ latest.md           # 最新报告
│  └─ report_<run_id>.md
├─ requirements.txt
└─ README.md
```

## 依赖

- Python 3.10+
- pandas

```bash
pip install -r requirements.txt
```

## 运行

```powershell
cd G:\Project\Market-Dynameics-Model\market-data-pipeline
python src\pipeline.py --symbols 600519.SH,000001.SZ,300750.SZ --days 60
```

常用参数：

| 参数 | 说明 |
|---|---|
| `--symbols` | 逗号分隔的标的，默认 5 只 |
| `--days` | 每只标的日线根数，默认 60 |
| `--max-pages` | 快照页数上限；0 表示全市场 |
| `--proxy` | 代理地址，默认 `http://127.0.0.1:10801` |
| `--no-proxy` | 直连 |
| `--out` | 输出根目录，默认本目录 |

示例：

```powershell
# 先快速跑 3 页快照做验证
python src\pipeline.py --max-pages 3 --days 20

# 全市场快照 + 60 日线
python src\pipeline.py --max-pages 0 --days 60
```

## 数据源

- 主源：新浪财经公开行情接口
  - 快照：`vip.stock.finance.sina.com.cn/.../Market_Center.getHQNodeData`
  - 日线：`quotes.sina.cn/.../CN_MarketDataService.getKLineData`
- 备用：东方财富（`push2.eastmoney.com` / `push2his.eastmoney.com`），主源失败时自动切换。
- 仅用于本地研究；请遵守数据源条款，不要转发行情数据。

## 输出结构

### `data/normalized/spot.csv`

| 列 | 说明 |
|---|---|
| market | `CN` |
| symbol | 代码（6 位 + 交易所后缀） |
| name | 名称 |
| price | 最新价 |
| pct_chg | 涨跌幅（%） |
| change | 涨跌额 |
| volume / amount | 成交量 / 成交额 |
| amplitude | 振幅（%） |
| high / low / open / prev_close | 价格 |
| turnover | 换手率（%） |
| pe | 市盈率 |
| market_cap / float_market_cap | 总市值 / 流通市值 |
| source | `eastmoney` |
| ts_event | 抓取时间（UTC ISO） |

### `data/normalized/bars.csv`

| 列 | 说明 |
|---|---|
| market | `CN` |
| symbol | 代码 |
| freq | `1d` |
| ts_event | 交易日 15:00 Asia/Shanghai 转 UTC |
| trade_date | 交易日 |
| open/high/low/close | 前复权价（`fqt=1`） |
| volume/amount | 成交量/额（Sina 日线 amount 可能为空） |
| amplitude/pct_chg/change/turnover | 当日指标（Sina 日线 turnover 可能为空） |
| adj_factor | v1 固定 1.0，后续由公司行为校准 |
| source | `eastmoney` |

### `data/raw/<run_id>/`

- `spot.json`：完整快照原始响应（含 total 与 rows）
- `bars_<symbol>.json`：每只标的日线原始记录

### `data/manifest.json`

记录 `run_id`、抓取时间、来源、代理、行数、标的列表和文件 SHA-256，便于复现与追溯。

## 报告

`reports/latest.md` 包含：

- 快照行数、日线行数；
- 涨幅前 5 / 跌幅前 5；
- 自选池最新收盘；
- 数据说明与局限。

## PDF 报告（QQ 推送用）

QQ 推送使用 PDF，而不是 Markdown：

```powershell
python src\make_report.py
python src\make_pdf.py
```

生成：

- `reports/market_report.md`：完整报告
- `reports/market_report_wechat.md`：去掉 H1 的公众号正文
- `reports/market_report.pdf`：A4 排版 PDF
- `reports/cover_market.png`：公众号封面

`make_pdf.py` 使用本机 Chrome 的 headless 打印，需要安装 Chrome；PDF 不依赖 pandoc。

## 当前边界

- v1 只做 A 股，不做美股；
- 只做日线和快照，不接实时流/Level-2；
- `adj_factor` 固定为 1，前复权由数据源 `fqt=1` 保证；公司行为模块后续补；
- 东方财富字段可能变化，解析层需要定期校验；
- 不构成投资建议。

## 后续扩展

1. 把 `spot`/`bars` 写入 Parquet，接 DuckDB；
2. 增加 `instruments` / `calendar` / `corporate_actions` 表；
3. 增加美股 adapter（Polygon/Yahoo）；
4. 把报告通过 QQ 推送（当前可由 agent 发送 `reports/latest.md`）。
