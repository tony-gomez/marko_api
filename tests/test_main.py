import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "environment": "test"}


def test_docs_are_hidden_in_production() -> None:
    client = TestClient(create_app(Settings(environment="production", _env_file=None)))

    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_settings_come_from_prefixed_environment_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARKO_ENVIRONMENT", "production")
    monkeypatch.setenv("MARKO_MAX_UPLOAD_BYTES", "1024")

    settings = Settings(_env_file=None)

    assert settings.is_production
    assert settings.max_upload_bytes == 1024


def test_optimize_returns_a_weight_per_ticker(client: TestClient, csv_bytes: bytes) -> None:
    response = client.post(
        "/optimize-portfolio",
        files={"file": ("returns.csv", csv_bytes, "text/csv")},
        data={"risk_level": "0.10", "max_weight": "0.5"},
    )

    body = response.json()
    assert response.status_code == 200
    assert list(body) == ["optimal_portfolio"]
    assert list(body["optimal_portfolio"]) == ["A", "B", "C", "D", "E"]
    assert sum(body["optimal_portfolio"].values()) == pytest.approx(1.0, abs=1e-5)
    assert max(body["optimal_portfolio"].values()) <= 0.5 + 1e-6


def test_optimize_explains_impossible_limits(client: TestClient, csv_bytes: bytes) -> None:
    response = client.post(
        "/optimize-portfolio",
        files={"file": ("returns.csv", csv_bytes, "text/csv")},
        data={"risk_level": "0.10", "max_weight": "0.1"},
    )

    assert response.status_code == 422
    assert "max_weight=0.1 is too low" in response.json()["detail"]


def test_optimize_rejects_a_file_that_is_not_returns(client: TestClient) -> None:
    response = client.post(
        "/optimize-portfolio",
        files={"file": ("returns.csv", b"not,a\nreturns,file\n", "text/csv")},
        data={"risk_level": "0.10", "max_weight": "0.5"},
    )

    assert response.status_code == 422
    assert "detail" in response.json()


@pytest.mark.parametrize(
    "form",
    [
        {"max_weight": "0.5"},  # risk_level missing
        {"risk_level": "0.10"},  # max_weight missing
        {"risk_level": "-1", "max_weight": "0.5"},
        {"risk_level": "0.10", "max_weight": "1.5"},
        {"risk_level": "abc", "max_weight": "0.5"},
    ],
)
def test_optimize_validates_form_fields(
    client: TestClient, csv_bytes: bytes, form: dict[str, str]
) -> None:
    response = client.post(
        "/optimize-portfolio", files={"file": ("returns.csv", csv_bytes, "text/csv")}, data=form
    )

    assert response.status_code == 422


def test_optimize_rejects_files_over_the_size_limit(csv_bytes: bytes) -> None:
    settings = Settings(environment="test", max_upload_bytes=1000, _env_file=None)

    response = TestClient(create_app(settings)).post(
        "/optimize-portfolio",
        files={"file": ("returns.csv", csv_bytes, "text/csv")},
        data={"risk_level": "0.10", "max_weight": "0.5"},
    )

    assert response.status_code == 413
