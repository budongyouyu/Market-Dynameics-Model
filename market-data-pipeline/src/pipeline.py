#!/usr/bin/env python3
"""Minimal A-share market data pipeline.

Fetches:
  1) a market-wide spot snapshot from Eastmoney;
  2) daily bars for a configurable symbol universe.

Stores raw responses, normalized CSV, a manifest, and a Markdown report.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

SPOT_URL = (
    "https://push2.eastmoney.com/api/qt/clist/get"
    "?pn={pn}&pz={pz}&po=1&np=1&fltt=2&invt=2&fid=f3"
    "&fs=m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23"
    "&fields=f12,f14,f2,f3,f4,f5,f6,f7,f15,f16,f17,f18,f8,f9,f20,f21"
)
KLINE_URL = (
    "https://push2his.eastmoney.com/api/qt/stock/kline/get"
    "?secid={secid}&klt=101&fqt=1&lmt={lmt}&end=20500101"
    "&fields1=f1,f2,f3,f4,f5,f6"
    "&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"
)

SINA_SPOT_URL = (
    "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
    "Market_Center.getHQNodeData?page={page}&num={num}&sort=symbol&asc=1"
    "&node=hs_a&symbol=&_s_r_a=page"
)
SINA_KLINE_URL = (
    "https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"
    "?symbol={symbol}&scale=240&ma=no&datalen={datalen}"
)

DEFAULT_SYMBOLS = "600519.SH,000001.SZ,300750.SZ,601318.SH,000858.SZ"

SPOT_MAP = {
    "f12": "symbol",
    "f14": "name",
    "f2": "price",
    "f3": "pct_chg",
    "f4": "change",
    "f5": "volume",
    "f6": "amount",
    "f7": "amplitude",
    "f15": "high",
    "f16": "low",
    "f17": "open",
    "f18": "prev_close",
    "f8": "turnover",
    "f9": "pe",
    "f20": "market_cap",
    "f21": "float_market_cap",
}


def secid(symbol: str) -> str:
    code, _, suffix = symbol.partition(".")
    suffix = suffix.upper()
    if suffix in {"SH", "SS"}:
        return f"1.{code}"
    if suffix == "SZ":
        return f"0.{code}"
    if code.startswith(("6", "5", "9")):
        return f"1.{code}"
    return f"0.{code}"


def build_opener(proxy: str | None) -> urllib.request.OpenerDirector:
    if proxy:
        handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        return urllib.request.build_opener(handler)
    return urllib.request.build_opener()


def fetch_json(opener: urllib.request.OpenerDirector, url: str, retries: int = 3) -> Any:
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with opener.open(req, timeout=25) as response:
                return json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - network errors are surfaced below
            last_error = exc
            if attempt < retries:
                time.sleep(0.4 * attempt)
    raise RuntimeError(f"request failed after {retries} attempts: {url} ({last_error})")


def fetch_spot(opener: urllib.request.OpenerDirector, max_pages: int = 0) -> tuple[list[dict], int]:
    pz = 100
    first = fetch_json(opener, SPOT_URL.format(pn=1, pz=pz))
    data = first.get("data") or {}
    total = int(data.get("total") or 0)
    diff = list(data.get("diff") or [])
    if not diff:
        raise RuntimeError("spot response has no rows")

    pages = max_pages if max_pages > 0 else max(1, math.ceil(total / pz))
    for pn in range(2, pages + 1):
        payload = fetch_json(opener, SPOT_URL.format(pn=pn, pz=pz))
        rows = (payload.get("data") or {}).get("diff") or []
        if not rows:
            break
        diff.extend(rows)
        if pn % 10 == 0:
            print(f"  spot page {pn}/{pages} ({len(diff)} rows)")
        time.sleep(0.05)
    return diff, total


def sina_symbol(symbol: str) -> str:
    code, _, suffix = symbol.partition(".")
    prefix = {"SH": "sh", "SS": "sh", "SZ": "sz", "BJ": "bj"}.get(suffix.upper(), "sh")
    return f"{prefix}{code}"


def normalize_sina_symbol(raw: str) -> str:
    raw = str(raw).lower()
    if raw.startswith(("sh", "sz", "bj")):
        code = raw[2:]
        suffix = {"sh": "SH", "sz": "SZ", "bj": "BJ"}[raw[:2]]
        return f"{code}.{suffix}"
    return raw.upper()


def fetch_spot_sina(opener: urllib.request.OpenerDirector, max_pages: int = 0) -> tuple[list[dict], int]:
    page = 1
    num = 100
    rows: list[dict] = []
    seen: set[str] = set()

    while True:
        if max_pages > 0 and page > max_pages:
            break
        payload = fetch_json(opener, SINA_SPOT_URL.format(page=page, num=num))
        batch = payload if isinstance(payload, list) else []
        if not batch:
            break
        for item in batch:
            key = str(item.get("symbol") or item.get("code") or "")
            if key and key not in seen:
                seen.add(key)
                rows.append(item)
        if len(batch) < num:
            break
        if page % 10 == 0:
            print(f"  sina spot page {page} ({len(rows)} rows)")
        page += 1
        time.sleep(0.12)

    return rows, len(rows)


def spot_frame_sina(rows: list[dict]) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    if frame.empty:
        return pd.DataFrame()

    rename = {
        "symbol": "raw_symbol",
        "code": "symbol",
        "name": "name",
        "trade": "price",
        "pricechange": "change",
        "changepercent": "pct_chg",
        "volume": "volume",
        "amount": "amount",
        "high": "high",
        "low": "low",
        "open": "open",
        "settlement": "prev_close",
        "turnoverratio": "turnover",
        "per": "pe",
        "mktcap": "market_cap_wan",
        "nmc": "float_market_cap_wan",
    }
    frame = frame.rename(columns=rename)

    for col in ["price", "change", "pct_chg", "volume", "amount", "high",
                "low", "open", "prev_close", "turnover", "pe",
                "market_cap_wan", "float_market_cap_wan"]:
        if col in frame.columns:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")

    frame["symbol"] = frame["raw_symbol"].astype(str).map(normalize_sina_symbol)
    frame["market"] = "CN"
    frame["source"] = "sina"
    frame["ts_event"] = datetime.now(timezone.utc).isoformat()

    if "prev_close" in frame.columns and "high" in frame.columns and "low" in frame.columns:
        frame["amplitude"] = (frame["high"] - frame["low"]) / frame["prev_close"] * 100.0
    else:
        frame["amplitude"] = None

    # Sina reports market cap in 10k CNY; normalize to CNY to match Eastmoney.
    frame["market_cap"] = frame.get("market_cap_wan", pd.Series(dtype=float)) * 10000.0
    frame["float_market_cap"] = frame.get("float_market_cap_wan", pd.Series(dtype=float)) * 10000.0

    keep = ["market", "symbol", "name", "price", "pct_chg", "change", "volume",
            "amount", "amplitude", "high", "low", "open", "prev_close",
            "turnover", "pe", "market_cap", "float_market_cap", "source", "ts_event"]
    for col in keep:
        if col not in frame.columns:
            frame[col] = None
    return frame[keep].copy()


def bars_frame_sina(opener: urllib.request.OpenerDirector, symbol: str, days: int) -> pd.DataFrame:
    payload = fetch_json(opener, SINA_KLINE_URL.format(symbol=sina_symbol(symbol), datalen=days))
    rows = payload if isinstance(payload, list) else []
    records = []
    prev_close = None
    for item in rows:
        day = item.get("day")
        if not day:
            continue
        close = float(item.get("close") or 0.0)
        change = (close - prev_close) if prev_close not in (None, 0) else None
        pct = (change / prev_close * 100.0) if change is not None and prev_close else None
        high = float(item.get("high") or 0.0)
        low = float(item.get("low") or 0.0)
        amplitude = ((high - low) / prev_close * 100.0) if prev_close else None
        ts = pd.Timestamp(f"{day} 15:00", tz="Asia/Shanghai").tz_convert("UTC").isoformat()
        records.append({
            "market": "CN",
            "symbol": symbol,
            "freq": "1d",
            "ts_event": ts,
            "trade_date": day,
            "open": float(item.get("open") or 0.0),
            "high": high,
            "low": low,
            "close": close,
            "volume": float(item.get("volume") or 0.0),
            "amount": None,
            "amplitude": amplitude,
            "pct_chg": pct,
            "change": change,
            "turnover": None,
            "adj_factor": 1.0,
            "source": "sina",
        })
        prev_close = close

    frame = pd.DataFrame(records)
    if not frame.empty:
        frame = frame.sort_values("trade_date").reset_index(drop=True)
    return frame


def spot_frame(rows: list[dict]) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    frame = frame.rename(columns=SPOT_MAP)
    keep = ["symbol", "name", "price", "pct_chg", "change", "volume", "amount",
            "amplitude", "high", "low", "open", "prev_close", "turnover", "pe",
            "market_cap", "float_market_cap"]
    for col in keep:
        if col not in frame.columns:
            frame[col] = None
    frame = frame[keep].copy()

    for col in keep[2:]:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")

    frame.insert(0, "market", "CN")
    frame["source"] = "eastmoney"
    frame["ts_event"] = datetime.now(timezone.utc).isoformat()
    return frame


def bars_frame(opener: urllib.request.OpenerDirector, symbol: str, days: int) -> pd.DataFrame:
    payload = fetch_json(opener, KLINE_URL.format(secid=secid(symbol), lmt=days))
    data = payload.get("data") or {}
    klines = data.get("klines") or []
    rows = []
    for line in klines:
        parts = line.split(",")
        if len(parts) < 11:
            continue
        date_s, open_s, close_s, high_s, low_s, volume_s, amount_s, amplitude_s, pct_s, change_s, turnover_s = parts[:11]
        ts = pd.Timestamp(f"{date_s} 15:00", tz="Asia/Shanghai").tz_convert("UTC").isoformat()
        rows.append({
            "market": "CN",
            "symbol": symbol,
            "freq": "1d",
            "ts_event": ts,
            "trade_date": date_s,
            "open": open_s,
            "high": high_s,
            "low": low_s,
            "close": close_s,
            "volume": volume_s,
            "amount": amount_s,
            "amplitude": amplitude_s,
            "pct_chg": pct_s,
            "change": change_s,
            "turnover": turnover_s,
            "adj_factor": 1.0,
            "source": "eastmoney",
        })

    frame = pd.DataFrame(rows)
    for col in ["open", "high", "low", "close", "volume", "amount",
                "amplitude", "pct_chg", "change", "turnover"]:
        if col in frame.columns:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
    if not frame.empty:
        frame = frame.sort_values("trade_date").reset_index(drop=True)
    return frame


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_report(root: Path, spot: pd.DataFrame, bars: pd.DataFrame, run_id: str, source: str) -> Path:
    lines = [f"# A股数据抓取报告 {run_id}", ""]
    lines.append(f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- 快照行数：{len(spot)}")
    lines.append(f"- 日线行数：{len(bars)}")
    lines.append("")

    if not spot.empty:
        lines.append("## 涨幅前 5")
        gainers = spot.nlargest(5, "pct_chg")[["symbol", "name", "price", "pct_chg"]]
        lines.extend(["| 代码 | 名称 | 价格 | 涨跌幅% |", "|---|---|---:|---:|"])
        for _, row in gainers.iterrows():
            lines.append(f"| {row['symbol']} | {row['name']} | {row['price']:.2f} | {row['pct_chg']:.2f} |")
        lines.append("")

        lines.append("## 跌幅前 5")
        losers = spot.nsmallest(5, "pct_chg")[["symbol", "name", "price", "pct_chg"]]
        lines.extend(["| 代码 | 名称 | 价格 | 涨跌幅% |", "|---|---|---:|---:|"])
        for _, row in losers.iterrows():
            lines.append(f"| {row['symbol']} | {row['name']} | {row['price']:.2f} | {row['pct_chg']:.2f} |")
        lines.append("")

    if not bars.empty:
        lines.append("## 自选池最新日线")
        lines.extend(["| 代码 | 交易日 | 收盘 | 涨跌幅% |", "|---|---|---:|---:|"])
        latest = bars.sort_values("trade_date").groupby("symbol", as_index=False).tail(1)
        for _, row in latest.iterrows():
            lines.append(f"| {row['symbol']} | {row['trade_date']} | {row['close']:.2f} | {row['pct_chg']:.2f} |")
        lines.append("")

    lines.append("## 数据说明")
    lines.append(f"- 来源：{source} 公开行情接口；仅用于本地研究。")
    lines.append("- 日线为前复权口径；`adj_factor` 暂固定为 1，后续由公司行为模块校准。")
    lines.append("- 原始响应保存在 `data/raw/<run_id>/`，标准化数据在 `data/normalized/`。")
    lines.append("")

    report = root / "reports" / "latest.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines), encoding="utf-8")
    (root / "reports" / f"report_{run_id}.md").write_text("\n".join(lines), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="A-share market data pipeline")
    parser.add_argument("--symbols", default=DEFAULT_SYMBOLS, help="comma-separated symbols")
    parser.add_argument("--days", type=int, default=60, help="daily bars to fetch per symbol")
    parser.add_argument("--max-pages", type=int, default=0, help="0 = fetch all spot pages")
    parser.add_argument("--proxy", default=os.environ.get("HTTPS_PROXY", "http://127.0.0.1:10801"))
    parser.add_argument("--no-proxy", action="store_true")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parents[1]))
    args = parser.parse_args()

    root = Path(args.out).resolve()
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    if not symbols:
        print("no symbols", file=sys.stderr)
        return 2

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    proxy = None if args.no_proxy else (args.proxy or None)
    opener = build_opener(proxy)

    print(f"run_id={run_id}")
    print(f"proxy={proxy or 'direct'}")
    print(f"symbols={symbols}")

    print("fetching spot ...")
    source = "sina"
    try:
        spot_rows, total = fetch_spot_sina(opener, args.max_pages)
        spot = spot_frame_sina(spot_rows)
    except Exception as exc:  # noqa: BLE001
        print(f"  sina failed, falling back to eastmoney: {exc}", file=sys.stderr)
        source = "eastmoney"
        spot_rows, total = fetch_spot(opener, args.max_pages)
        spot = spot_frame(spot_rows)
    print(f"spot rows={len(spot)} / total={total} (source={source})")

    print("fetching daily bars ...")
    bar_frames = []
    for symbol in symbols:
        try:
            try:
                frame = bars_frame_sina(opener, symbol, args.days)
            except Exception as exc:  # noqa: BLE001
                print(f"  {symbol}: sina failed, trying eastmoney: {exc}", file=sys.stderr)
                frame = bars_frame(opener, symbol, args.days)
            print(f"  {symbol}: {len(frame)} bars")
            if not frame.empty:
                bar_frames.append(frame)
        except Exception as exc:  # noqa: BLE001
            print(f"  {symbol}: FAILED {exc}", file=sys.stderr)
        time.sleep(0.1)

    bars = pd.concat(bar_frames, ignore_index=True) if bar_frames else pd.DataFrame()

    raw_dir = root / "data" / "raw" / run_id
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "spot.json").write_text(
        json.dumps({"total": total, "rows": spot_rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    for symbol in symbols:
        safe = symbol.replace(".", "_")
        frame = bars[bars["symbol"] == symbol] if not bars.empty else pd.DataFrame()
        (raw_dir / f"bars_{safe}.json").write_text(
            json.dumps(frame.to_dict(orient="records"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    norm_dir = root / "data" / "normalized"
    norm_dir.mkdir(parents=True, exist_ok=True)
    spot.to_csv(norm_dir / "spot.csv", index=False, encoding="utf-8-sig")
    bars.to_csv(norm_dir / "bars.csv", index=False, encoding="utf-8-sig")
    (norm_dir / f"spot_{run_id}.csv").write_text(spot.to_csv(index=False), encoding="utf-8")
    (norm_dir / f"bars_{run_id}.csv").write_text(bars.to_csv(index=False), encoding="utf-8")

    files = {
        str(p.relative_to(root)): sha256(p)
        for p in [norm_dir / "spot.csv", norm_dir / "bars.csv", raw_dir / "spot.json"]
        if p.exists()
    }
    manifest = {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "market": "CN",
        "proxy": proxy,
        "spot_total": total,
        "spot_rows": len(spot),
        "bar_rows": len(bars),
        "symbols": symbols,
        "files": files,
        "notes": "fqt=1 front-adjusted daily bars; adj_factor fixed to 1.0 in v1",
    }
    (root / "data" / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    report = write_report(root, spot, bars, run_id, source)
    print(f"report={report}")
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
