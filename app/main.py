from fastapi import FastAPI

from app.db import init_db
from app.routers import cci, meity

app = FastAPI(title="Orders Scraper Subscription API")


@app.on_event("startup")
def startup():
    init_db()


app.include_router(meity.router)
app.include_router(cci.router)
