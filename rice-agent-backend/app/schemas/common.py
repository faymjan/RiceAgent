from pydantic import BaseModel


class ErrorResponse(BaseModel):
    error: str
    detail: str


class BaseResponse(BaseModel):
    request_id: str
