from typing import Optional, TypeVar

from fastapi import HTTPException, status

T = TypeVar("T")


# the 404 for something the caller can't have, with the message the frontend shows
def not_found(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


# the row a lookup found, or a 404 with this message when it found nothing
def found_or_404(row: Optional[T], detail: str) -> T:
    if row is None:
        raise not_found(detail)
    return row
