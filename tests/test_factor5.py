"""Comprehensive unit, causality, accounting, and CLI tests for Factor5."""
from __future__ import annotations

import copy
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from factor5.analytics import (
    compute_exit_forensics,
    compute_regime_breakdown,
    compute_relative_risk_metrics,
    compute_vix_validation,
    run_dev_parameter_grid,
    run_monte_carlo_trades,
    run_risk_layer_ablation,
)
from factor5.cli import main as cli_main
from factor5.config import apply_overrides, load_config
from factor5.data import load_aligned_data, validate_ohlcv
from factor5.decision_engine import DecisionEngine, format_waterfall, normalize_weights
from factor5.engine import BacktestEngine
from factor5.factors import FACTOR_NAMES, compute_factor_diagnostics, compute_factors
from factor5.portfolio import Portfolio
from factor5.stress import (
    apply_credit_freeze,
    apply_equity_crash,
    apply_overnight_gap_shock,
    apply_stagflation_grind,
    apply_volatility_burst,
)

ROOT = Path(__file__).resolve().parent.parent


def _synthetic_pair(n: int = 340, start: float = 100.0, drift: float = 0.0007) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(11)
    idx = pd.bdate_range("2022-01-03", periods=n)
    rets = drift + rng.normal(0.0, 0.01, size=n)
    closes = start * np.cumprod(1.0 + rets)
    opens = np.concatenate([[start], closes[:-1]]) * (1.0 + rng.normal(0.0, 0.001, size=n))
    highs = np.maximum(opens, closes) * (1.0 + np.abs(rng.normal(0.0, 0.003, size=n)))
    lows = np.minimum(opens, closes) * (1.0 - np.abs(rng.normal(0.0, 0.003, size=n)))
    vols = rng.integers(1_000_000, 4_000_000, size=n).astype(float)
    asset = pd.DataFrame({"Open": opens, "High": highs, "Low": lows, "Close": closes, "Volume": vols}, index=idx)
    aux = pd.DataFrame(
        {
            "HYG_Close": 80.0 * np.cumprod(1.0 + 0.0003 + rng.normal(0.0, 0.004, size=n)),
            "IEF_Close": 100.0 * np.cumprod(1.0 + 0.0001 + rng.normal(0.0, 0.003, size=n)),
        },
        index=idx,
    )
    return asset, aux


def test_validate_ohlcv_rejects_bad_rows():
    asset, _ = _synthetic_pair(10)
    bad_hl = asset.copy()
    bad_hl.iloc[2, bad_hl.columns.get_loc("High")] = bad_hl.iloc[2]["Low"] - 1.0
    with pytest.raises(ValueError, match="High >= Low"):
        validate_ohlcv(bad_hl)

    bad_neg = asset.copy()
    bad_neg.iloc[0, bad_neg.columns.get_loc("Close")] = -5.0
    with pytest.raises(ValueError, match="non-positive"):
        validate_ohlcv(bad_neg)

    bad_col = asset.drop(columns=["Volume"])
    with pytest.raises(ValueError, match="missing required"):
        validate_ohlcv(bad_col)


def test_portfolio_accounting_exact():
    p = Portfolio(initial_capital=10_000.0, symbol="SPY")
    buy_fill = p.buy(fill_price=100.0, commission_rate=0.001, budget=5_000.0)
    assert buy_fill is not None
    assert buy_fill.shares == 49
    assert p.in_position
    assert p.cash == pytest.approx(10_000.0 - 49 * 100.0 * 1.001, abs=1e-9)

    sell_fill = p.sell_all(fill_price=110.0, commission_rate=0.001)
    assert sell_fill is not None
    assert not p.in_position
    net_pnl = sell_fill.cash_delta + buy_fill.cash_delta
    assert p.cash == pytest.approx(10_000.0 + net_pnl, abs=1e-9)


def test_factors_bounded_and_bit_exact_causal():
    asset, aux = _synthetic_pair(340)
    f_orig = compute_factors(asset, aux)
    for col in FACTOR_NAMES:
        valid = f_orig[col].dropna()
        assert len(valid) > 50
        assert (valid >= -1.000001).all() and (valid <= 1.000001).all()

    cutoff = 290
    asset_mut = asset.copy()
    aux_mut = aux.copy()
    asset_mut.iloc[cutoff:] = asset_mut.iloc[cutoff:] * 3.0
    aux_mut.iloc[cutoff:, 0] = aux_mut.iloc[cutoff:, 0] * 0.25
    f_mut = compute_factors(asset_mut, aux_mut)

    pd.testing.assert_frame_equal(
        f_orig.iloc[:cutoff][list(FACTOR_NAMES)],
        f_mut.iloc[:cutoff][list(FACTOR_NAMES)],
        rtol=1e-12,
        atol=1e-12,
    )


def test_normalize_weights_and_overrides():
    cfg = load_config(ROOT / "config/strategy.yaml")
    w = normalize_weights(cfg["factors"]["weights"], [k for k in FACTOR_NAMES if k != "credit_stress_spread"])
    assert "credit_stress_spread" not in w
    assert sum(w.values()) == pytest.approx(1.0, abs=1e-12)

    ovr = apply_overrides(cfg, symbol="qqq", stop_loss_pct=3.0, weights_override="trend_regime=0.5,volume_conviction=0.0")
    assert ovr["product"]["symbol"] == "QQQ"
    assert ovr["strategy"]["stop_loss_pct"] == 3.0
    assert ovr["factors"]["weights"]["volume_conviction"] == 0.0
    # Original config stays untouched
    assert cfg["product"]["symbol"] == "SPY"


def test_volatility_veto_and_waterfall_formatting():
    weights = {k: 0.2 for k in FACTOR_NAMES}
    de = DecisionEngine(weights, entry_threshold=0.18, exit_threshold=-0.10, vol_veto_threshold=-0.70)
    row = pd.Series(
        {
            "trend_regime": 0.9,
            "pullback_rsi": 0.6,
            "volatility_regime": -0.85,
            "volume_conviction": 0.8,
            "credit_stress_spread": 0.7,
        }
    )
    dec = de.decide(row, in_position=False)
    assert dec.action == "STAY_OUT"
    assert dec.vetoed is True
    assert "Volatility veto" in dec.reason
    wf = format_waterfall("2024-01-05", 470.5, dec, weights)
    assert "Composite Score" in wf and "volatility_regime" in wf


def test_next_bar_open_fill_and_cash_reconciliation():
    cfg = copy.deepcopy(load_config(ROOT / "config/strategy.yaml"))
    cfg["costs"]["commission_pct"] = 0.05
    cfg["costs"]["slippage_bps"] = 3.0
    idx = pd.bdate_range("2024-01-02", periods=6)
    asset = pd.DataFrame(
        {
            "Open": [100.0, 105.0, 106.0, 107.0, 108.0, 109.0],
            "High": [101.0, 106.0, 107.0, 108.0, 109.0, 110.0],
            "Low": [99.5, 104.5, 105.5, 106.5, 107.5, 108.5],
            "Close": [100.0, 105.5, 106.5, 107.5, 108.5, 109.5],
            "Volume": [1e6] * 6,
        },
        index=idx,
    )
    factors = pd.DataFrame({k: [0.8, 0.8, 0.8, -0.8, -0.8, -0.8] for k in FACTOR_NAMES}, index=idx)
    res = BacktestEngine(cfg).run(asset, factors, idx[0].strftime("%Y-%m-%d"), idx[-1].strftime("%Y-%m-%d"))
    tr = res["trades"].iloc[0]
    assert tr["entry_date"] == idx[1].strftime("%Y-%m-%d")
    assert tr["exit_date"] == idx[4].strftime("%Y-%m-%d")
    assert tr["entry_price"] == pytest.approx(105.0 * 1.0003, rel=1e-6)
    assert res["metrics"]["Final Portfolio ($)"] == pytest.approx(100_000.0 + tr["pnl_dollars"], abs=0.05)


def test_stop_loss_intraday_and_gap_down_open():
    cfg = copy.deepcopy(load_config(ROOT / "config/strategy.yaml"))
    cfg["costs"]["commission_pct"] = 0.0
    cfg["costs"]["slippage_bps"] = 0.0
    cfg["strategy"]["stop_loss_pct"] = 2.5

    # Case A: Intraday Low breach -> filled at exact stop 97.5
    idx = pd.bdate_range("2024-02-01", periods=4)
    a_low = pd.DataFrame(
        {"Open": [100, 100, 99, 96], "High": [101, 101, 99.5, 97], "Low": [99, 99, 95, 95], "Close": [100, 100, 96, 96], "Volume": [1e6] * 4},
        dtype=float,
        index=idx,
    )
    fac = pd.DataFrame({k: [0.8] * 4 for k in FACTOR_NAMES}, index=idx)
    r_low = BacktestEngine(cfg).run(a_low, fac, idx[0].strftime("%Y-%m-%d"), idx[-1].strftime("%Y-%m-%d"))
    assert r_low["trades"].iloc[0]["exit_type"] == "STOP_LOSS"
    assert r_low["trades"].iloc[0]["exit_price"] == pytest.approx(97.5, rel=1e-6)

    # Case B: Gap-down Open at 91.0 -> filled conservatively at 91.0, NOT 97.5!
    a_gap = pd.DataFrame(
        {"Open": [100, 100, 91, 92], "High": [101, 101, 93, 93], "Low": [99, 99, 90, 91], "Close": [100, 100, 92, 92], "Volume": [1e6] * 4},
        dtype=float,
        index=idx,
    )
    r_gap = BacktestEngine(cfg).run(a_gap, fac, idx[0].strftime("%Y-%m-%d"), idx[-1].strftime("%Y-%m-%d"))
    assert r_gap["trades"].iloc[0]["exit_type"] == "STOP_LOSS"
    assert r_gap["trades"].iloc[0]["exit_price"] == pytest.approx(91.0, rel=1e-6)


def test_trailing_stop_ratchets_strictly_post_close():
    cfg = copy.deepcopy(load_config(ROOT / "config/strategy.yaml"))
    cfg["costs"]["commission_pct"] = 0.0
    cfg["costs"]["slippage_bps"] = 0.0
    cfg["strategy"]["stop_loss_pct"] = 10.0
    cfg["strategy"]["trailing_activation_pct"] = 6.0
    cfg["strategy"]["trailing_stop_pct"] = 3.5

    idx = pd.bdate_range("2024-04-01", periods=5)
    # Bar 1 enters @ 100; bar 2 closes @ 110 (activates trail: 110 * 0.965 = 106.15); bar 3 hits Low 105 -> exits 106.15
    asset = pd.DataFrame(
        {"Open": [100, 100, 101, 109, 104], "High": [101, 102, 112, 110, 105], "Low": [99, 99, 100, 105, 103], "Close": [100, 101, 110, 105.5, 104], "Volume": [1e6] * 5},
        dtype=float,
        index=idx,
    )
    fac = pd.DataFrame({k: [0.8] * 5 for k in FACTOR_NAMES}, index=idx)
    res = BacktestEngine(cfg).run(asset, fac, idx[0].strftime("%Y-%m-%d"), idx[-1].strftime("%Y-%m-%d"))
    t0 = res["trades"].iloc[0]
    assert t0["exit_type"] == "TRAILING_STOP"
    assert t0["exit_price"] == pytest.approx(110.0 * 0.965, rel=1e-5)


def test_circuit_breaker_halts_permanently():
    cfg = copy.deepcopy(load_config(ROOT / "config/strategy.yaml"))
    cfg["costs"]["commission_pct"] = 0.0
    cfg["costs"]["slippage_bps"] = 0.0
    cfg["strategy"]["stop_loss_pct"] = 20.0
    cfg["strategy"]["risk_per_trade_pct"] = 20.0
    cfg["targets_and_limits"]["max_overall_drawdown_pct"] = 10.0
    idx = pd.bdate_range("2024-03-01", periods=8)
    asset = pd.DataFrame(
        {"Open": [100, 100, 82, 82, 85, 88, 90, 92], "High": [101, 101, 83, 83, 86, 89, 91, 93], "Low": [99, 99, 81, 81, 84, 87, 89, 91], "Close": [100, 100, 82, 82, 85, 88, 90, 92], "Volume": [1e6] * 8},
        dtype=float,
        index=idx,
    )
    fac = pd.DataFrame({k: [0.9] * 8 for k in FACTOR_NAMES}, index=idx)
    res = BacktestEngine(cfg).run(asset, fac, idx[0].strftime("%Y-%m-%d"), idx[-1].strftime("%Y-%m-%d"))
    assert res["metrics"]["Circuit Breaker Triggered"] is True
    assert res["equity_curve"]["shares"].iloc[-1] == 0


def test_stress_scenarios_preserve_ohlcv_invariants():
    asset, aux = _synthetic_pair(260)
    for fn in (
        lambda a: apply_equity_crash(a, 100, 0.25, 15),
        lambda a: apply_volatility_burst(a, 100, 2.0, 30),
        lambda a: apply_overnight_gap_shock(a, 100, 0.10),
        lambda a: apply_stagflation_grind(a, 100, -0.001, 60),
    ):
        shocked = fn(asset)
        validate_ohlcv(shocked, label="shocked")
    cf = apply_credit_freeze(aux, 100, 0.15, 15)
    assert (cf["HYG_Close"] > 0).all()


def test_cost_monotonicity_and_diagnostics_on_real_data():
    cfg = load_config(ROOT / "config/strategy.yaml")
    asset, aux = load_aligned_data(cfg, root_dir=ROOT)
    factors = compute_factors(asset, aux, cfg["factors"]["params"])
    eng = BacktestEngine(cfg)
    # With stops/limits disabled, higher transaction costs strictly reduce net return
    cfg_nostop = copy.deepcopy(cfg)
    cfg_nostop["strategy"]["stop_loss_pct"] = 99.0
    cfg_nostop["strategy"]["trailing_activation_pct"] = 999.0
    cfg_nostop["targets_and_limits"]["daily_loss_limit_pct"] = 999.0
    cfg_nostop["targets_and_limits"]["monthly_loss_limit_pct"] = 999.0
    cfg_nostop["targets_and_limits"]["max_overall_drawdown_pct"] = 999.0
    eng_ns = BacktestEngine(cfg_nostop)
    r0 = eng_ns.run(asset, factors, cfg["splits"]["dev_start"], cfg["splits"]["dev_end"], cost_multiplier=0.0)
    r1 = eng_ns.run(asset, factors, cfg["splits"]["dev_start"], cfg["splits"]["dev_end"], cost_multiplier=1.0)
    r3 = eng_ns.run(asset, factors, cfg["splits"]["dev_start"], cfg["splits"]["dev_end"], cost_multiplier=3.0)
    assert r0["metrics"]["Total Return (%)"] >= r1["metrics"]["Total Return (%)"] >= r3["metrics"]["Total Return (%)"]

    r1 = eng.run(asset, factors, cfg["splits"]["dev_start"], cfg["splits"]["dev_end"], cost_multiplier=1.0)

    corr_df, ic_df = compute_factor_diagnostics(asset, factors, cfg["splits"]["dev_start"], cfg["splits"]["dev_end"])
    assert corr_df.shape == (5, 5)
    assert len(ic_df) == 5
    for col in ("ic_5d", "ic_20d", "ic_60d", "ic_120d"):
        assert col in ic_df.columns

    regime_df = compute_regime_breakdown(r1["equity_curve"], factors)
    assert not regime_df.empty
    mc = run_monte_carlo_trades(r1["trades"], 100_000.0, iterations=200, seed=7)
    assert "max_dd_p50_pct" in mc

    rr = compute_relative_risk_metrics(r1["equity_curve"], r1["trades"])
    assert 0.0 <= rr["beta"] <= 1.0
    assert rr["max_dd_duration_days"] >= 0

    ex_df = compute_exit_forensics(r1["trades"])
    assert int(ex_df["count"].sum()) == len(r1["trades"])

    # Exact penny reconciliation on full span
    r_full = eng.run(asset, factors, cfg["splits"]["dev_start"], cfg["splits"]["holdout_end"])
    sum_pnl = float(r_full["trades"]["pnl_dollars"].sum())
    unr = float(r_full["open_position"]["unrealized_pnl_dollars"]) if r_full["open_position"] else 0.0
    assert r_full["metrics"]["Final Portfolio ($)"] == pytest.approx(100_000.0 + sum_pnl + unr, abs=0.50)

    vix_df, vix_summary = compute_vix_validation(cfg, factors, r_full["decisions"], root_dir=ROOT)
    assert not vix_df.empty
    assert vix_summary["corr_vix_vs_vol_regime"] < -0.3  # higher VIX -> lower vol_regime score


def test_dev_parameter_grid_and_risk_layer():
    cfg = load_config(ROOT / "config/strategy.yaml")
    asset, aux = load_aligned_data(cfg, root_dir=ROOT)
    factors = compute_factors(asset, aux, cfg["factors"]["params"])
    grid = run_dev_parameter_grid(cfg, asset, factors)
    assert len(grid) == 25
    assert {"entry_threshold", "stop_loss_pct", "dev_sharpe"}.issubset(grid.columns)

    rl = run_risk_layer_ablation(cfg, asset, factors, fixed_size_pct=60.0)
    assert len(rl) == 7
    assert "halted" in rl.columns

    # Exposure-matched benchmark must be present and match strategy's avg exposure
    res = BacktestEngine(cfg).run(asset, factors, cfg["splits"]["dev_start"], cfg["splits"]["dev_end"])
    assert "exposure_matched_metrics" in res
    assert res["exposure_matched_metrics"]["Avg Exposure (%)"] == pytest.approx(res["metrics"]["Avg Exposure (%)"], abs=0.05)

    # Breaker-off ablation never halts
    from factor5.analytics import run_ablation_suite
    ab_nb = run_ablation_suite(cfg, asset, factors, disable_breaker=True)
    assert not ab_nb["dev_halted"].any()
    assert not ab_nb["holdout_halted"].any()


def test_daily_loss_pause_blocks_next_open():
    """A daily loss >= limit at close t MUST block the BUY that would fill at open t+1."""
    cfg = copy.deepcopy(load_config(ROOT / "config/strategy.yaml"))
    cfg["costs"]["commission_pct"] = 0.0
    cfg["costs"]["slippage_bps"] = 0.0
    cfg["strategy"]["stop_loss_pct"] = 10.0
    cfg["strategy"]["risk_per_trade_pct"] = 10.0
    cfg["targets_and_limits"]["daily_loss_limit_pct"] = 1.5
    cfg["targets_and_limits"]["monthly_loss_limit_pct"] = 99.0
    cfg["targets_and_limits"]["max_overall_drawdown_pct"] = 99.0

    # Bar 0: signal BUY -> fills bar 1 Open @ 100
    # Bar 1: drops to Close 97 (-2.85% equity drop!) AND signal SELL -> closes bar 2 Open
    # Bar 2: signal BUY at bar 2 Close after a -2% day on bar 2? Better: bar 1 triggers daily pause AND exits via stop
    idx = pd.bdate_range("2024-05-01", periods=5)
    asset = pd.DataFrame(
        {
            "Open": [100.0, 100.0, 100.0, 100.0, 100.0],
            "High": [101.0, 101.0, 101.0, 101.0, 101.0],
            "Low": [99.0, 88.0, 99.0, 99.0, 99.0],  # Bar 1 intraday hits 10% stop -> exits @ 90 (-10% daily!)
            "Close": [100.0, 90.0, 100.0, 100.0, 100.0],
            "Volume": [1e6] * 5,
        },
        index=idx,
    )
    cfg["strategy"]["stop_cooldown_days"] = 0  # Isolate daily_loss_limit from stop cooldown!
    fac = pd.DataFrame({k: [0.9, 0.9, 0.9, 0.9, 0.9] for k in FACTOR_NAMES}, index=idx)
    res = BacktestEngine(cfg).run(asset, fac, idx[0].strftime("%Y-%m-%d"), idx[-1].strftime("%Y-%m-%d"))
    # Bar 1 close must show daily_loss_limit_cooldown vetoing bar 2 Open entry!
    d1 = res["decisions"].iloc[1]
    assert d1["vetoed"] == 1
    assert "daily_loss_limit_cooldown" in d1["reason"]
    # Bar 2 is flat with 0% daily loss -> allowed to queue BUY for bar 3 Open
    assert res["open_position"] is not None
    assert res["open_position"]["entry_date"] == idx[3].strftime("%Y-%m-%d")


def test_monthly_loss_pause_blocks_rest_of_month():
    cfg = copy.deepcopy(load_config(ROOT / "config/strategy.yaml"))
    cfg["costs"]["commission_pct"] = 0.0
    cfg["costs"]["slippage_bps"] = 0.0
    cfg["strategy"]["stop_loss_pct"] = 6.0
    cfg["strategy"]["risk_per_trade_pct"] = 6.0
    cfg["strategy"]["stop_cooldown_days"] = 0
    cfg["targets_and_limits"]["daily_loss_limit_pct"] = 99.0
    cfg["targets_and_limits"]["monthly_loss_limit_pct"] = 5.0
    cfg["targets_and_limits"]["max_overall_drawdown_pct"] = 99.0

    # Days 0-3 in May, Day 4 in June
    idx = pd.to_datetime(["2024-05-28", "2024-05-29", "2024-05-30", "2024-05-31", "2024-06-03", "2024-06-04"])
    asset = pd.DataFrame(
        {
            "Open": [100.0, 100.0, 100.0, 100.0, 100.0, 100.0],
            "High": [101.0, 101.0, 101.0, 101.0, 101.0, 101.0],
            "Low": [99.0, 93.0, 99.0, 99.0, 99.0, 99.0],  # May 29 stops out -6% -> pauses rest of May!
            "Close": [100.0, 94.0, 100.0, 100.0, 100.0, 100.0],
            "Volume": [1e6] * 6,
        },
        index=idx,
    )
    fac = pd.DataFrame({k: [0.9] * 6 for k in FACTOR_NAMES}, index=idx)
    res = BacktestEngine(cfg).run(asset, fac, "2024-05-28", "2024-06-04")
    # Blocked on May 29, 30, 31; unblocked on June 3 (enters June 4 Open)
    assert "monthly_loss_limit" in res["decisions"].iloc[1]["reason"]
    assert "monthly_loss_limit" in res["decisions"].iloc[2]["reason"]
    assert "monthly_loss_limit" in res["decisions"].iloc[3]["reason"]
    assert res["decisions"].iloc[4]["action"] == "BUY"


def test_sortino_true_downside_deviation_and_first_period_targets():
    from factor5.engine import compute_portfolio_metrics
    import numpy as np

    pv = pd.Series([100.0, 102.0, 101.0, 103.0, 102.0])
    m = compute_portfolio_metrics(pv, 100.0, num_trades=1)
    rets = np.diff(pv.values) / pv.values[:-1]
    dd = np.sqrt(np.mean(np.minimum(rets, 0.0) ** 2))
    expected_sortino = (np.mean(rets) / dd) * np.sqrt(252.0)
    assert m["Sortino Ratio"] == pytest.approx(expected_sortino, rel=1e-3)

    # First week and first month must be counted (not dropped by pct_change().dropna())
    cfg = load_config(ROOT / "config/strategy.yaml")
    asset, aux = load_aligned_data(cfg, root_dir=ROOT)
    factors = compute_factors(asset, aux, cfg["factors"]["params"])
    res = BacktestEngine(cfg).run(asset, factors, "2020-01-01", "2020-03-31")
    assert res["targets"]["monthly"]["periods"] == 3  # Jan, Feb, Mar


def test_adj_close_dividend_scaling_applied():
    cfg = load_config(ROOT / "config/strategy.yaml")
    raw_a, raw_x = load_aligned_data(cfg, root_dir=ROOT, adjust_dividends=False)
    adj_a, adj_x = load_aligned_data(cfg, root_dir=ROOT, adjust_dividends=True)
    # Historical SPY and HYG adjusted closes are strictly lower than unadjusted in 2019
    assert adj_a["Close"].iloc[0] < raw_a["Close"].iloc[0]
    assert adj_x["HYG_Close"].iloc[0] < raw_x["HYG_Close"].iloc[0]
    # OHLC invariants preserved
    validate_ohlcv(adj_a, label="adj_SPY")


def test_cli_explain_and_signal_run_cleanly(capsys):
    rc = cli_main(["explain", "--date", "2020-02-24", "--in-position"])
    assert rc == 0
    captured = capsys.readouterr().out
    assert "SELL" in captured and "credit_stress_spread" in captured

    with pytest.raises(ValueError, match="Future date"):
        cli_main(["explain", "--date", "2099-01-01"])

    rc2 = cli_main(["signal"])
    assert rc2 == 0
    sig_out = capsys.readouterr().out
    assert "Risk Plan" in sig_out and "Hard Stop" in sig_out
