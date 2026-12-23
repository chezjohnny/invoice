from decimal import Decimal
from math import ceil
from typing import Annotated, Self

from pydantic import BaseModel, Field

# What the columns hold: SQLite would round a third decimal without a word, and
# takes no integer beyond 64 bits.
Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Quantity = Annotated[int, Field(ge=1, le=1_000_000)]
Stock = Annotated[int, Field(ge=-1_000_000_000, le=1_000_000_000)]


class PagedResponse[T](BaseModel):
    items: list[T]
    total: int
    page: int
    per_page: int
    pages: int

    @classmethod
    def build(cls, items: list[T], total: int, page: int, per_page: int) -> Self:
        return cls(
            items=items,
            total=total,
            page=page,
            per_page=per_page,
            pages=ceil(total / per_page) if total else 1,
        )
