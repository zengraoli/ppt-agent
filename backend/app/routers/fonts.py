from fastapi import APIRouter

from ..services.fonts import public_list

router = APIRouter(prefix="/api/fonts", tags=["fonts"])


@router.get("")
def list_fonts():
    return public_list()
