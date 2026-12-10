import numpy as np
import pandas as pd
import pytest

from app.optimizer import TRADING_DAYS_PER_YEAR, InfeasibleError, optimize_portfolio


def annual_volatility(returns: pd.DataFrame, weights: dict[str, float]) -> float:
    w = np.array([weights[c] for c in returns.columns])
    return float(np.sqrt(w @ (returns.cov().to_numpy() * TRADING_DAYS_PER_YEAR) @ w))


def annual_return(returns: pd.DataFrame, weights: dict[str, float]) -> float:
    w = np.array([weights[c] for c in returns.columns])
    return float(w @ returns.mean().to_numpy() * TRADING_DAYS_PER_YEAR)


def test_weights_cover_every_ticker_and_sum_to_one(returns: pd.DataFrame) -> None:
    weights = optimize_portfolio(returns, risk_level=0.10, max_weight=0.5)

    assert list(weights) == ["A", "B", "C", "D", "E"]
    assert sum(weights.values()) == pytest.approx(1.0, abs=1e-5)
    assert all(w >= 0 for w in weights.values())


def test_no_weight_exceeds_max_weight(returns: pd.DataFrame) -> None:
    weights = optimize_portfolio(returns, risk_level=1.0, max_weight=0.3)

    assert max(weights.values()) <= 0.3 + 1e-6


def test_volatility_stays_within_risk_level(returns: pd.DataFrame) -> None:
    weights = optimize_portfolio(returns, risk_level=0.08, max_weight=1.0)

    # The limit binds: the optimizer spends the whole risk budget, and no more.
    assert annual_volatility(returns, weights) == pytest.approx(0.08, abs=1e-4)


def test_without_limits_everything_goes_to_the_highest_return_asset(
    returns: pd.DataFrame,
) -> None:
    weights = optimize_portfolio(returns, risk_level=10.0, max_weight=1.0)

    best_asset = str(returns.mean().idxmax())
    assert weights[best_asset] == pytest.approx(1.0, abs=1e-6)


def test_weight_cap_fills_the_best_assets_first(returns: pd.DataFrame) -> None:
    weights = optimize_portfolio(returns, risk_level=10.0, max_weight=0.4)

    ranked = returns.mean().sort_values(ascending=False).index
    assert [weights[t] for t in ranked] == pytest.approx([0.4, 0.4, 0.2, 0.0, 0.0], abs=1e-6)


def test_a_larger_risk_budget_never_lowers_expected_return(returns: pd.DataFrame) -> None:
    achieved = [
        annual_return(returns, optimize_portfolio(returns, risk_level=risk, max_weight=0.6))
        for risk in (0.06, 0.10, 0.15, 0.25)
    ]

    assert achieved == sorted(achieved)


def test_beats_random_portfolios_that_meet_the_same_limits(returns: pd.DataFrame) -> None:
    weights = optimize_portfolio(returns, risk_level=0.10, max_weight=0.5)
    optimal = annual_return(returns, weights)

    rng = np.random.default_rng(0)
    for candidate in rng.dirichlet(np.ones(5), size=5000):
        as_dict = dict(zip(returns.columns, candidate, strict=True))
        if candidate.max() <= 0.5 and annual_volatility(returns, as_dict) <= 0.10:
            assert annual_return(returns, as_dict) <= optimal + 1e-9


def test_rejects_a_weight_cap_that_cannot_reach_full_investment(returns: pd.DataFrame) -> None:
    with pytest.raises(InfeasibleError, match="max_weight"):
        optimize_portfolio(returns, risk_level=1.0, max_weight=0.1)


def test_rejects_a_risk_level_below_the_minimum_achievable(returns: pd.DataFrame) -> None:
    with pytest.raises(InfeasibleError, match="lowest achievable"):
        optimize_portfolio(returns, risk_level=0.001, max_weight=1.0)
