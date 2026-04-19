from pydantic import BaseModel, EmailStr


class MeitySubscribeRequest(BaseModel):
    email: EmailStr


class CCISubscribeRequest(BaseModel):
    email: EmailStr
    case_number: str
    case_year: str


class SubscriptionResponse(BaseModel):
    message: str
