#!/usr/bin/env python3
"""Build a WeChat-friendly A-share market snapshot report from normalized CSV."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SPOT = ROOT / "data" / "normalized" / "spot.csv"
BARS = ROOT / "data" / "normalized" / "bars.csv"
OUT = ROOT / "reports" / "market_report.md"


def fmt_pct(value: float) -> str:
    return f"{value:+.2f}%"


def fmt_code(value: object) -> str:
    text = str(value)
    if "." in text:
        code, suffix = text.split(".", 1)
        return f"{code.zfill(6)}.{suffix}"
    return text.zfill(6)


def main() -> None:
    spot = pd.read_csv(SPOT)
    bars = pd.read_csv(BARS)
    spot["pct_chg"] = pd.to_numeric(spot["pct_chg"], errors="coerce")
    spot["amount"] = pd.to_numeric(spot["amount"], errors="coerce")

    ts = pd.to_datetime(spot["ts_event"].iloc[0], utc=True, errors="coerce")
    report_date = ts.tz_convert("Asia/Shanghai").strftime("%Y年%m月%d日") if pd.notna(ts) else datetime.now().strftime("%Y年%m月%d日")

    n = len(spot)
    up = int((spot["pct_chg"] > 0).sum())
    down = int((spot["pct_chg"] < 0).sum())
    flat = int((spot["pct_chg"] == 0).sum())
    median = float(spot["pct_chg"].median())
    mean = float(spot["pct_chg"].mean())
    amount_yi = float(spot["amount"].sum() / 1e8)
    amount_wanyi = amount_yi / 10000.0
    strong_up = int((spot["pct_chg"] >= 9.8).sum())
    strong_down = int((spot["pct_chg"] <= -9.8).sum())

    def table(frame: pd.DataFrame, include_amount: bool = True) -> list[str]:
        if include_amount:
            lines = ["| 代码 | 名称 | 最新价 | 涨跌幅 | 成交额(亿) |", "|---|---|---:|---:|---:|"]
            for _, row in frame.iterrows():
                amount = row["amount"] / 1e8 if pd.notna(row["amount"]) else float("nan")
                lines.append(
                    f"| {fmt_code(row['symbol'])} | {row['name']} | {row['price']:.2f} | "
                    f"{fmt_pct(row['pct_chg'])} | {amount:.2f} |"
                )
        else:
            lines = ["| 代码 | 名称 | 最新价 | 涨跌幅 |", "|---|---|---:|---:|"]
            for _, row in frame.iterrows():
                lines.append(
                    f"| {fmt_code(row['symbol'])} | {row['name']} | {row['price']:.2f} | {fmt_pct(row['pct_chg'])} |"
                )
        return lines

    top_up = spot.nlargest(8, "pct_chg")
    top_down = spot.nsmallest(8, "pct_chg")
    top_amount = spot.nlargest(5, "amount")

    bars["trade_date"] = pd.to_datetime(bars["trade_date"], errors="coerce")
    latest = bars.sort_values("trade_date").groupby("symbol", as_index=False).tail(1).sort_values("trade_date", ascending=False)
    code_to_name = {str(s).split(".")[0].zfill(6): name for s, name in zip(spot["symbol"], spot["name"])}
    latest["name"] = latest["symbol"].astype(str).str.split(".").str[0].str.zfill(6).map(code_to_name).fillna("")

    lines = [
        f"# A股市场快照：{up}只上涨，成交额{amount_wanyi:.2f}万亿",
        "",
        f"> {report_date}收盘数据速览。基于公开行情接口整理，仅用于研究，不构成投资建议。",
        "",
        "## 一、市场温度",
        "",
        f"今天市场整体偏暖：**{n}** 只个股有交易数据，其中 **{up}** 只上涨、**{down}** 只下跌、**{flat}** 只平盘。",
        "",
        f"涨跌幅中位数 **{fmt_pct(median)}**，平均值 **{fmt_pct(mean)}**；涨幅超过 9.8% 的个股 **{strong_up}** 只，跌幅超过 9.8% 的 **{strong_down}** 只。",
        "",
        f"全市场成交额约 **{amount_yi:.0f} 亿元（约 {amount_wanyi:.2f} 万亿元）**。",
        "",
        "## 二、涨幅榜",
        "",
        "> 含新股与北交所标的，涨跌幅口径为当日收盘相对前收盘，未做涨停/跌停分类。N猎奇为新股首日，涨幅不具可比性。",
        "",
    ]
    lines.extend(table(top_up))
    lines += ["", "## 三、跌幅榜", ""]
    lines.extend(table(top_down))
    lines += ["", "## 四、成交额前列", "", "成交额高不代表方向，只说明当天资金关注度高。", ""]
    lines.extend(table(top_amount))
    lines += ["", "## 五、自选池表现", ""]
    lines += ["| 代码 | 名称 | 交易日 | 收盘 | 涨跌幅 |", "|---|---|---|---:|---:|"]
    for _, row in latest.iterrows():
        pct = row["pct_chg"]
        pct_s = fmt_pct(float(pct)) if pd.notna(pct) else "—"
        lines.append(f"| {fmt_code(row['symbol'])} | {row['name']} | {row['trade_date'].strftime('%Y-%m-%d')} | {row['close']:.2f} | {pct_s} |")
    lines += [
        "",
        "## 六、数据说明",
        "",
        "- 数据源：Sina 公开行情接口；快照覆盖沪深京 A 股，日线为前复权口径。",
        f"- 快照样本：{n} 只；自选池日线：{len(bars)} 行。",
        "- Sina 日线的 `amount`、`turnover` 可能为空；本报告不补造缺失值。",
        "- 本文是数据快照，不是择时建议；涨跌幅榜中的 ST/新股请单独判断风险。",
        "",
        f"*报告生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*",
        "",
    ]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
