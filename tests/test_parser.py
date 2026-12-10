import pandas as pd
import pytest

from app.parser import InvalidFileError, parse_returns


def test_parses_tickers_and_drops_the_empty_first_row(
    csv_bytes: bytes, returns: pd.DataFrame
) -> None:
    parsed = parse_returns(csv_bytes)

    assert list(parsed.columns) == ["A", "B", "C", "D", "E"]
    assert len(parsed) == len(returns)
    assert parsed.to_numpy() == pytest.approx(returns.to_numpy())


def test_drops_days_where_any_ticker_is_missing(returns: pd.DataFrame) -> None:
    returns.iloc[10, 2] = None

    parsed = parse_returns(returns.to_csv().encode())

    assert len(parsed) == len(returns) - 1


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "could not be read"),
        (b"\xff\xfe\x00binary", "could not be read"),
        (b"date,A\n2024-01-01,0.01\n", "at least 2 ticker columns"),
        (b"date,A,B\n2024-01-01,0.01,abc\n", "non-numeric"),
        (b"date,A,B\n2024-01-01,0.01,0.02\n", "at least 30 days"),
    ],
)
def test_rejects_unusable_files(content: bytes, message: str) -> None:
    with pytest.raises(InvalidFileError, match=message):
        parse_returns(content)


def test_rejects_infinite_values(returns: pd.DataFrame) -> None:
    returns.iloc[0, 0] = float("inf")

    with pytest.raises(InvalidFileError, match="infinite"):
        parse_returns(returns.to_csv().encode())
