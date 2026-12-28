"""Offline OHLCV CSV loading, integrity validation, and strict inner-join alignment."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

REQUIRED_OHLCV = ("Open", "High", "Low", "Close", "Volume")


def validate_ohlcv(df: pd.DataFrame, label: str = "dataset") -> List[str]:
    """Validate OHLCV columns, numeric types, and price invariants.

    Raises ValueError on hard structural defects; returns list of non-fatal warnings.
    """
    missing = [col for col in REQUIRED_OHLCV if col not in df.columns]
    if missing:
        raise ValueError(f"{label}: missing required OHLCV columns: {missing}")
    if len(df) == 0:
        raise ValueError(f"{label}: dataset is empty")

    warnings: List[str] = []
    for col in ("Open", "High", "Low", "Close"):
        if not pd.api.types.is_numeric_dtype(df[col]):
            raise ValueError(f"{label}: column '{col}' must be numeric")
        if df[col].isna().any():
            raise ValueError(f"{label}: column '{col}' contains NaN values")
        if (df[col] <= 0).any():
            raise ValueError(f"{label}: column '{col}' contains non-positive prices")

    if (df["High"] < df["Low"]).any():
        bad = int((df["High"] < df["Low"]).sum())
        raise ValueError(f"{label}: {bad} row(s) violate High >= Low")
    if (df["Volume"] < 0).any():
        warnings.append(f"{label}: negative volume detected")
    if (df["Volume"] == 0).sum() > 0.5 * len(df):
        warnings.append(f"{label}: >50% of volume values are zero")
    if not df.index.is_monotonic_increasing:
        raise ValueError(f"{label}: index must be strictly sorted ascending")
    if df.index.has_duplicates:
        raise ValueError(f"{label}: duplicate dates detected")
    return warnings


def read_ohlcv_csv(path: Path) -> pd.DataFrame:
    """Read a daily OHLCV CSV, sort ascending, deduplicate, and validate."""
    if not path.exists():
        raise FileNotFoundError(
            f"Missing data file: {path}. Fetch it with `python scripts/fetch_data.py`."
        )
    df = pd.read_csv(path)
    if "Date" not in df.columns:
        raise ValueError(f"{path.name}: missing required 'Date' column")
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.sort_values("Date").drop_duplicates(subset=["Date"], keep="last").set_index("Date")
    df = df[list(REQUIRED_OHLCV)].astype(float)
    validate_ohlcv(df, label=path.name)
    return df


def load_aligned_data(
    cfg: Dict[str, Any],
    root_dir: Optional[Path] = None,
    symbol_override: Optional[str] = None,
    min_bars: int = 504,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Load primary equity/ETF OHLCV and cross-asset credit/treasury closes.

    Performs an inner join on trading dates so no synthetic or forward-filled bars enter the simulation.
    """
    base = root_dir or Path.cwd()
    data_dir = base / cfg["product"]["data_dir"]
    sym = (symbol_override or cfg["product"]["symbol"]).upper()
    credit_sym = cfg["product"]["credit_risk_symbol"].upper()
    treasury_sym = cfg["product"]["treasury_symbol"].upper()

    asset_df = read_ohlcv_csv(data_dir / f"{sym}_daily.csv")
    credit_df = read_ohlcv_csv(data_dir / f"{credit_sym}_daily.csv")
    treasury_df = read_ohlcv_csv(data_dir / f"{treasury_sym}_daily.csv")

    common_idx = (
        asset_df.index.intersection(credit_df.index)
        .intersection(treasury_df.index)
        .sort_values()
    )
    if len(common_idx) < min_bars:
        raise ValueError(
            f"Expected at least {min_bars} aligned trading days (>=2 years), got {len(common_idx)}"
        )

    return (
        asset_df.loc[common_idx].copy(),
        pd.DataFrame(
            {
                "HYG_Close": credit_df.loc[common_idx, "Close"],
                "IEF_Close": treasury_df.loc[common_idx, "Close"],
            },
            index=common_idx,
        ),
    )
