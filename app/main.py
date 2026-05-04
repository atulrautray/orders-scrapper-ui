from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db import init_db
from app.routers import cci, meity


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Orders Scraper Subscription API", lifespan=lifespan)

app.include_router(meity.router)
app.include_router(cci.router)
