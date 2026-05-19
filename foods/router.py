from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from auth import get_current_user
from foods.models import BarcodeLookupResponse
from foods.service import BarcodeLookupError, lookup_barcode_food

router = APIRouter(tags=["foods-v2"])


@router.get(
    "/barcode/{barcode}",
    response_model=BarcodeLookupResponse,
    response_model_exclude_none=True,
)
async def lookup_barcode_endpoint(
    barcode: str,
    _user=Depends(get_current_user),
) -> BarcodeLookupResponse | JSONResponse:
    try:
        return await lookup_barcode_food(barcode)
    except BarcodeLookupError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.error,
                "message": exc.message,
            },
        )
