"""Product catalog endpoints. Reads require auth; writes require an admin user."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.deps import get_current_user, require_csrf
from ..core.errors import AppError
from ..models import User
from ..schemas.product import ProductCreate, ProductOut
from ..services import product_service

router = APIRouter(prefix="/products", tags=["products"])

ReadUser = Annotated[User, Depends(get_current_user)]
WriteUser = Annotated[User, Depends(require_csrf)]
DbSession = Annotated[Session, Depends(get_db)]


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product_endpoint(
    payload: ProductCreate,
    user: WriteUser,
    db: DbSession,
) -> ProductOut:
    if not user.is_admin:
        raise AppError(403, "forbidden", "Admin privileges required.")
    try:
        product = product_service.create_product(db, payload)
    except product_service.DuplicateProductError as exc:
        raise AppError(409, "duplicate_product", str(exc)) from exc
    return ProductOut.model_validate(product)


@router.get("", response_model=list[ProductOut])
def list_products_endpoint(
    user: ReadUser,
    db: DbSession,
    category: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int | None, Query(ge=1, le=500)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ProductOut]:
    del user
    products = product_service.list_products(
        db, category=category, limit=limit, offset=offset
    )
    return [ProductOut.model_validate(product) for product in products]
