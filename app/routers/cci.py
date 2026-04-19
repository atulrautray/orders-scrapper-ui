import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status

from app.db import get_conn
from app.models import CCISubscribeRequest, SubscriptionResponse

router = APIRouter(prefix="/v1/subscribe/cci", tags=["cci"])


@router.post("", response_model=SubscriptionResponse, status_code=status.HTTP_201_CREATED)
def subscribe(body: CCISubscribeRequest, conn: sqlite3.Connection = Depends(get_conn)):
    try:
        conn.execute(
            "INSERT INTO cci_subscriptions (email, case_number, case_year) VALUES (?, ?, ?)",
            (body.email, body.case_number, body.case_year),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Subscription already exists")
    return {"message": f"{body.email} subscribed to CCI case {body.case_number}/{body.case_year}"}


@router.delete("", response_model=SubscriptionResponse)
def unsubscribe(body: CCISubscribeRequest, conn: sqlite3.Connection = Depends(get_conn)):
    cursor = conn.execute(
        "DELETE FROM cci_subscriptions WHERE email = ? AND case_number = ? AND case_year = ?",
        (body.email, body.case_number, body.case_year),
    )
    if cursor.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    return {"message": f"{body.email} unsubscribed from CCI case {body.case_number}/{body.case_year}"}
