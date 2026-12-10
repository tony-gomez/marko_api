"""Markowitz mean-variance portfolio optimisation.

Finds the weights with the highest expected return such that:

- the portfolio's annualised volatility is at most ``risk_level``
- every weight is between 0 and ``max_weight`` (no short selling)
- the weights add up to 1 (fully invested)
"""

import numpy as np
import pandas as pd
from scipy.optimize import minimize

TRADING_DAYS_PER_YEAR = 252


class InfeasibleError(ValueError):
    """No portfolio satisfies the requested limits."""


def optimize_portfolio(
    returns: pd.DataFrame, risk_level: float, max_weight: float
) -> dict[str, float]:
    """Return the optimal weight per asset for a table of daily returns (one column per asset)."""
    n_assets = returns.shape[1]
    max_weight = min(max_weight, 1.0)
    if n_assets * max_weight < 1 - 1e-9:
        raise InfeasibleError(
            f"max_weight={max_weight:g} is too low: {n_assets} assets capped at that weight "
            f"cannot add up to 100%. It must be at least {1 / n_assets:.4f}."
        )

    # Inputs of the model, annualised: expected return per asset and how assets move together.
    expected_returns = returns.mean().to_numpy() * TRADING_DAYS_PER_YEAR
    covariance = returns.cov().to_numpy() * TRADING_DAYS_PER_YEAR

    def variance(weights: np.ndarray) -> float:
        return float(weights @ covariance @ weights)

    bounds = [(0.0, max_weight)] * n_assets
    fully_invested = {
        "type": "eq",
        "fun": lambda w: w.sum() - 1.0,
        "jac": lambda w: np.ones(n_assets),
    }
    options = {"ftol": 1e-12, "maxiter": 1000}

    # Step 1: the least risky portfolio the weight cap allows. It tells us whether
    # risk_level is reachable at all, and it is a valid starting point for step 2.
    safest = minimize(
        variance,
        x0=np.full(n_assets, 1 / n_assets),
        jac=lambda w: 2 * covariance @ w,
        method="SLSQP",
        bounds=bounds,
        constraints=[fully_invested],
        options=options,
    )
    if not safest.success:
        raise RuntimeError(f"Minimum-variance step failed: {safest.message}")
    min_volatility = float(np.sqrt(max(safest.fun, 0.0)))
    if min_volatility > risk_level:
        raise InfeasibleError(
            f"risk_level={risk_level:g} is too low: with max_weight={max_weight:g} the lowest "
            f"achievable annualised volatility is {min_volatility:.4f}."
        )

    # Step 2: the highest expected return without exceeding the risk budget.
    constraints = [fully_invested]
    # A portfolio is never more volatile than its most volatile asset, so above that
    # level the risk limit cannot bind and is left out.
    if risk_level < np.sqrt(covariance.diagonal().max()):
        constraints.append(
            {
                "type": "ineq",  # SLSQP convention: fun(w) >= 0
                "fun": lambda w: risk_level**2 - variance(w),
                "jac": lambda w: -2 * covariance @ w,
            }
        )
    best = minimize(
        lambda w: -float(w @ expected_returns),
        x0=safest.x,
        jac=lambda w: -expected_returns,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options=options,
    )
    if not best.success:
        raise RuntimeError(f"Maximum-return step failed: {best.message}")

    # Remove solver noise (weights like 1e-17 or -1e-12) and make the sum exactly 1.
    weights = np.clip(best.x, 0.0, max_weight)
    weights[weights < 1e-8] = 0.0
    weights /= weights.sum()
    return {
        str(ticker): round(float(w), 6) for ticker, w in zip(returns.columns, weights, strict=True)
    }
