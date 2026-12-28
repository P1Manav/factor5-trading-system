"""Fetch validated daily OHLCV CSVs from Yahoo Finance chart API into data/.

Keeps all backtests 100% offline-reproducible using bundled CSV files.
Usage:
    python scripts/fetch_data.py
    python scripts/fetch_data.py --symbols SPY HYG IEF QQQ IWM --start 2019-01-01
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"


def fetch_yahoo_daily(symbol: str, start: str, end: str) -> pd.DataFrame:
    start_ts = int(dt.datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp())
    end_ts = int(
        (dt.datetime.strptime(end, "%Y-%m-%d") + dt.timedelta(days=1))
        .replace(tzinfo=dt.timezone.utc)
        .timestamp()
    )
    encoded = urllib.parse.quote(symbol, safe="")
    url = (
        f"https://query2.finance.yahoo.com/v8/finance/chart/{encoded}"
        f"?period1={start_ts}&period2={end_ts}&interval=1d&events=history&includeAdjustedClose=true"
    )
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            )
        },
    )
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            break
        except Exception as exc:
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    else:
        raise RuntimeError(f"Failed to fetch {symbol}: {last_err}")

    chart = payload.get("chart", {})
    if chart.get("error"):
        raise RuntimeError(f"Yahoo Finance error for {symbol}: {chart['error']}")
    result = chart["result"][0]
    timestamps = result["timestamp"]
    quote = result["indicators"]["quote"][0]
    adj_list = result["indicators"].get("adjclose", [{}])[0].get("adjclose", quote["close"])

    dates = [
        dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).strftime("%Y-%m-%d")
        for ts in timestamps
    ]
    df = pd.DataFrame(
        {
            "Date": dates,
            "Open": quote["open"],
            "High": quote["high"],
            "Low": quote["low"],
            "Close": quote["close"],
            "Adj Close": adj_list,
            "Volume": quote["volume"],
        }
    )
    df = df.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    df["Volume"] = df["Volume"].fillna(0).astype("int64")
    df = df.drop_duplicates(subset=["Date"], keep="last").sort_values("Date").reset_index(drop=True)
    if (df["Close"] <= 0).any() or (df["High"] < df["Low"]).any():
        raise ValueError(f"OHLCV sanity check failed for {symbol}")
    return df


def main() -> int:
    parser = argparse.ArgumentParser(description="Download daily OHLCV CSVs into data/")
    parser.add_argument(
        "--symbols",
        nargs="+",
        default=["SPY", "HYG", "IEF", "^VIX", "QQQ", "IWM"],
        help="Ticker symbols (default: all 6 project files)",
    )
    parser.add_argument("--start", default="2019-01-01", help="Start date YYYY-MM-DD")
    parser.add_argument("--end", default=dt.date.today().isoformat(), help="End date YYYY-MM-DD")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for sym in args.symbols:
        safe = sym.replace("^", "").replace(".", "_")
        out = DATA_DIR / f"{safe}_daily.csv"
        df = fetch_yahoo_daily(sym, args.start, args.end)
        df.to_csv(out, index=False)
        print(f"[OK] {sym}: {len(df)} bars ({df['Date'].iloc[0]} -> {df['Date'].iloc[-1]}) -> {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
