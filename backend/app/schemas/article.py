import uuid
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.common import Price, Stock


class ArticleBase(BaseModel):
    name: str
    description: str = ""
    unit_price: Decimal
    vat_rate_override: Decimal | None = Field(None, ge=0, le=1)


class ArticleInput(ArticleBase):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    unit_price: Price


class ArticleCreate(ArticleInput):
    stock_quantity: Stock = 0


class ArticleUpdate(ArticleInput):
    """Without the stock: an edit form open while an invoice is issued would put
    the articles it took back. ArticleStockUpdate sets it."""


class ArticleStockUpdate(BaseModel):
    stock_quantity: Stock


class ArticleResponse(ArticleBase):
    id: uuid.UUID
    tenant_id: uuid.UUID
    stock_quantity: int
    is_archived: bool

    model_config = ConfigDict(from_attributes=True)


class ArticleListItem(ArticleResponse):
    # Computed on read, never stored: from issued and paid invoice lines, and
    # from stock withdrawals (tasting, promotion, loss…) for what left unbilled.
    sold_quantity: int
    withdrawn_quantity: int
