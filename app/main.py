"""
VoiceOrder — web server (FastAPI).

Run with:   uvicorn app.main:app --reload
Then open:  http://localhost:8000

Pages
  /            home
  /salesman    phone app for salesmen (voice order taking)
  /office      live dashboard for the distributor's office

API (JSON)
  GET   /api/products
  GET   /api/shops
  GET   /api/salesmen
  POST  /api/parse                    {"text": "..."} -> parsed shop + items
  POST  /api/orders                   create an order
  GET   /api/orders?limit=50          latest orders
  GET   /api/orders/{id}
  PATCH /api/orders/{id}/status       {"status": "packed"}
  PATCH /api/shops/{id}/phone         {"phone": "9876543210"} save shop's WhatsApp number
  GET   /api/dashboard                numbers for the office dashboard
Interactive API docs: http://localhost:8000/docs
"""
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import database as db
from .parser import parse_order

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()          # creates data/voiceorder.db with demo data on first run
    yield


app = FastAPI(title="VoiceOrder", version="1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ----------------------------- pages ---------------------------------------

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/salesman", include_in_schema=False)
def salesman_page():
    return FileResponse(STATIC_DIR / "salesman.html")


@app.get("/office", include_in_schema=False)
def office_page():
    return FileResponse(STATIC_DIR / "office.html")


# ----------------------------- request models ------------------------------

class ParseIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class OrderItemIn(BaseModel):
    product_id: int
    qty: float = Field(gt=0, le=100000)


class OrderIn(BaseModel):
    shop_id: int
    salesman_id: int
    items: list[OrderItemIn] = Field(min_length=1)
    raw_text: str = ""
    lat: Optional[float] = None
    lng: Optional[float] = None


class StatusIn(BaseModel):
    status: str


class PhoneIn(BaseModel):
    phone: str = Field(min_length=10, max_length=20)


# ----------------------------- API -----------------------------------------

@app.get("/api/products")
def products():
    return db.list_products()


@app.get("/api/shops")
def shops():
    return db.list_shops()


@app.get("/api/salesmen")
def salesmen():
    return db.list_salesmen()


@app.post("/api/parse")
def parse(body: ParseIn):
    return parse_order(body.text, db.list_products(), db.list_shops())


@app.post("/api/orders", status_code=201)
def create_order(body: OrderIn):
    try:
        return db.create_order(body.model_dump())
    except db.OrderError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/orders")
def orders(limit: int = Query(50, ge=1, le=500)):
    return db.list_orders(limit)


@app.get("/api/orders/{order_id}")
def order(order_id: int):
    o = db.get_order(order_id)
    if not o:
        raise HTTPException(status_code=404, detail="Order not found.")
    return o


@app.patch("/api/orders/{order_id}/status")
def change_status(order_id: int, body: StatusIn):
    try:
        return db.update_status(order_id, body.status)
    except db.OrderError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.patch("/api/shops/{shop_id}/phone")
def change_shop_phone(shop_id: int, body: PhoneIn):
    try:
        return db.update_shop_phone(shop_id, body.phone)
    except db.OrderError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/dashboard")
def dashboard():
    return db.dashboard()
