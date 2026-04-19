import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status

from app.db import get_conn
from app.models import MeitySubscribeRequest, SubscriptionResponse

router = APIRouter(prefix="/v1/subscribe/meity", tags=["meity"])


@router.post("", response_model=SubscriptionResponse, status_code=status.HTTP_201_CREATED)
def subscribe(body: MeitySubscribeRequest, conn: sqlite3.Connection = Depends(get_conn)):
    try:
        conn.execute(
            "INSERT INTO meity_subscriptions (email) VALUES (?)",
            (body.email,),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already subscribed")
    return {"message": f"{body.email} subscribed to MEITY updates"}


@router.delete("", response_model=SubscriptionResponse)
def unsubscribe(body: MeitySubscribeRequest, conn: sqlite3.Connection = Depends(get_conn)):
    cursor = conn.execute(
        "DELETE FROM meity_subscriptions WHERE email = ?",
        (body.email,),
    )
    if cursor.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    return {"message": f"{body.email} unsubscribed from MEITY updates"}
