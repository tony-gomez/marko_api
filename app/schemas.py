"""Request and response models."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"]
    environment: str


class OptimizeResponse(BaseModel):
    optimal_portfolio: dict[str, float]
