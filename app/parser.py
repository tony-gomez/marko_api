"""Turns an uploaded CSV into a clean table of daily returns."""

from io import BytesIO

import numpy as np
import pandas as pd

MIN_ASSETS = 2
MIN_OBSERVATIONS = 30


class InvalidFileError(ValueError):
    """The uploaded file is not a usable table of daily returns."""


def parse_returns(content: bytes) -> pd.DataFrame:
    """Parse a CSV with dates in the first column and one column of daily returns per ticker."""
    try:
        table = pd.read_csv(BytesIO(content), index_col=0)
    except (ValueError, UnicodeDecodeError) as exc:  # includes pandas' parser errors
        raise InvalidFileError("The file could not be read as CSV.") from exc

    if table.shape[1] < MIN_ASSETS:
        raise InvalidFileError(
            f"The file must have a date column and at least {MIN_ASSETS} ticker columns."
        )

    non_numeric = [str(c) for c in table.columns if not pd.api.types.is_numeric_dtype(table[c])]
    if non_numeric:
        raise InvalidFileError(f"These columns contain non-numeric values: {non_numeric}.")

    # Drop days with any gap: the first row is usually empty (no previous price to
    # compute a return from), and covariance needs every asset observed on the same days.
    returns = table.astype(float).dropna()
    if not np.isfinite(returns.to_numpy()).all():
        raise InvalidFileError("The file contains infinite values.")
    if len(returns) < MIN_OBSERVATIONS:
        raise InvalidFileError(
            f"The file must have at least {MIN_OBSERVATIONS} days with a return for every "
            f"ticker; found {len(returns)}."
        )
    return returns
