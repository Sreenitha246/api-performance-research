from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProductBase(BaseModel):
    """Fields shared by create, update and response schemas."""

    # Remove leading/trailing spaces from strings before validating
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    price: float = Field(gt=0)
    quantity: int = Field(ge=0)
    category: str = Field(min_length=1, max_length=50)


class ProductCreate(ProductBase):
    """Body of POST /products."""


class ProductUpdate(ProductBase):
    """Body of PUT /products/{id}. PUT replaces the whole product,
    so every field is required, same as create."""


class ProductResponse(ProductBase):
    """What the API returns. Adds the server-generated fields."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime