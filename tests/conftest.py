import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def returns() -> pd.DataFrame:
    """Two years of synthetic daily returns for five assets, riskier ones earning more."""
    rng = np.random.default_rng(7)
    daily_mean = np.array([0.0001, 0.0003, 0.0005, 0.0007, 0.0009])
    daily_vol = np.array([0.002, 0.006, 0.010, 0.014, 0.018])
    data = rng.normal(daily_mean, daily_vol, size=(504, 5))
    dates = pd.bdate_range("2023-01-02", periods=504)
    return pd.DataFrame(data, index=dates, columns=["A", "B", "C", "D", "E"])


@pytest.fixture
def csv_bytes(returns: pd.DataFrame) -> bytes:
    """The returns as an upload, with the empty first row real files have."""
    with_empty_first_row = pd.concat(
        [pd.DataFrame(np.nan, index=[pd.Timestamp("2022-12-30")], columns=returns.columns), returns]
    )
    return with_empty_first_row.to_csv().encode()


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(environment="test", _env_file=None)))
