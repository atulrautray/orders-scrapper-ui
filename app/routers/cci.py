import psycopg2

from fastapi import APIRouter, Depends, HTTPException, status

from app.db import get_conn
from app.models import CCISubscribeRequest, SubscriptionResponse

router = APIRouter(prefix="/v1/subscribe/cci", tags=["cci"])


@router.post("", response_model=SubscriptionResponse, status_code=status.HTTP_201_CREATED)
def subscribe(body: CCISubscribeRequest, conn=Depends(get_conn)):
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO cci_subscriptions (email, case_number, case_year) VALUES (%s, %s, %s)",
                (body.email, body.case_number, body.case_year),
            )
    except psycopg2.errors.UniqueViolation:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Subscription already exists")
    return {"message": f"{body.email} subscribed to CCI case {body.case_number}/{body.case_year}"}


@router.delete("", response_model=SubscriptionResponse)
def unsubscribe(body: CCISubscribeRequest, conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM cci_subscriptions WHERE email = %s AND case_number = %s AND case_year = %s",
            (body.email, body.case_number, body.case_year),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    return {"message": f"{body.email} unsubscribed from CCI case {body.case_number}/{body.case_year}"}
