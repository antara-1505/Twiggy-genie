from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.carts import router as cart_router
from app.api.chat import router as chat_router
from app.api.orders import router as orders_router
from app.api.profile import router as profile_router
from app.api.restaurants import router as restaurant_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Schema is managed by Alembic (`alembic upgrade head`)
    yield


app = FastAPI(title="Twiggy Genie API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(cart_router)
app.include_router(restaurant_router)
app.include_router(orders_router)


@app.get("/")
def root():
    return {
        "message": "Twiggy Commerce API is running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }