import os
from contextlib import asynccontextmanager

import anyio.to_thread

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import Base, engine, get_db
from app.monitor import start_monitor

# Create the tables if they don't exist yet (safe to run repeatedly).
Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Start the optional diagnostic sampler (does nothing unless enabled)."""
    # Diagnostic only: raise the worker-thread limit (default 40) when requested.
    if os.getenv("THREAD_TOKENS"):
        anyio.to_thread.current_default_thread_limiter().total_tokens = int(os.environ["THREAD_TOKENS"])
    task = start_monitor()
    yield
    if task is not None:
        task.cancel()


app = FastAPI(
    lifespan=lifespan,
    title="Product Management API",
    description="Mini-project for evaluating API reliability and performance under load.",
    version="1.0.0",
)


def get_product_or_404(db: Session, product_id: int) -> models.Product:
    """Fetch a product by ID or raise a 404 error."""
    product = db.get(models.Product, product_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with id {product_id} not found",
        )
    return product


@app.get("/health")
def health_check():
    """Simple liveness check. Not part of the experiment."""
    return {"status": "ok"}


@app.post(
    "/products",
    response_model=schemas.ProductResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_product(payload: schemas.ProductCreate, db: Session = Depends(get_db)):
    product = models.Product(**payload.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@app.get("/products", response_model=list[schemas.ProductResponse])
def list_products(
    skip: int = Query(0, ge=0, description="Number of products to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum products to return"),
    db: Session = Depends(get_db),
):
    stmt = select(models.Product).order_by(models.Product.id).offset(skip).limit(limit)
    return db.scalars(stmt).all()


@app.get("/products/{product_id}", response_model=schemas.ProductResponse)
def get_product(product_id: int, db: Session = Depends(get_db)):
    return get_product_or_404(db, product_id)


@app.put("/products/{product_id}", response_model=schemas.ProductResponse)
def update_product(
    product_id: int, payload: schemas.ProductUpdate, db: Session = Depends(get_db)
):
    product = get_product_or_404(db, product_id)
    for field, value in payload.model_dump().items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    return product


@app.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, db: Session = Depends(get_db)):
    product = get_product_or_404(db, product_id)
    db.delete(product)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)