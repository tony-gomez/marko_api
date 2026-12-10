"""HTTP routes. Keep them thin: parse the request, call the logic, shape the response."""

from typing import Annotated, cast

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status

from app.config import Settings
from app.optimizer import InfeasibleError, optimize_portfolio
from app.parser import InvalidFileError, parse_returns
from app.schemas import HealthResponse, OptimizeResponse

router = APIRouter()


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/health")
async def health(settings: SettingsDep) -> HealthResponse:
    return HealthResponse(status="ok", environment=settings.environment)


# A plain `def`: FastAPI runs it in a worker thread, so the number crunching
# does not block other requests.
@router.post("/optimize-portfolio")
def optimize(
    settings: SettingsDep,
    file: Annotated[UploadFile, File(description="CSV of daily returns; the header is the ticker")],
    risk_level: Annotated[
        float, Form(gt=0, description="Maximum annualised volatility, e.g. 0.12 for 12%")
    ],
    max_weight: Annotated[
        float, Form(gt=0, le=1, description="Maximum weight per asset, e.g. 0.15 for 15%")
    ],
) -> OptimizeResponse:
    content = file.file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"The file is larger than the {settings.max_upload_bytes} byte limit.",
        )
    try:
        returns = parse_returns(content)
        weights = optimize_portfolio(returns, risk_level=risk_level, max_weight=max_weight)
    except (InvalidFileError, InfeasibleError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return OptimizeResponse(optimal_portfolio=weights)
