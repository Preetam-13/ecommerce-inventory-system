from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import Base, engine
from app.errors import register_error_handlers
from app.routers import auth, cart, orders, products


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)  # creates missing tables; use Alembic for real schema changes
    yield


app = FastAPI(
    title="E-Commerce Order Management & Inventory API",
    version="1.0.0",
    description="Catalog, cart, orders and stock reservation that cannot oversell.",
    lifespan=lifespan,
)
register_error_handlers(app)
for router in (auth.router, products.router, cart.router, orders.router):
    app.include_router(router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}
