from pydantic import BaseModel, Field, field_validator
from typing import Literal

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class _Credentials(BaseModel):
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN)

    @field_validator("email", mode="before")
    @classmethod
    def normalise_email(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class RegisterRequest(_Credentials):
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(_Credentials):
    password: str = Field(min_length=1, max_length=128)


class SimulationRequest(BaseModel):
    commodity: Literal["crude_oil"]
    percentage_change: float = Field(gt=-100, allow_inf_nan=False)
    countries: list[str] = Field(min_length=1, max_length=20)
