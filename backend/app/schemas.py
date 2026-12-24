from datetime import date
from math import isfinite
from pydantic import BaseModel, EmailStr, Field, ConfigDict, field_validator, model_validator

class Register(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)

    @field_validator('password')
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        if len(value.encode('utf-8')) > 72:
            raise ValueError('Password is too long for the configured password hashing scheme')
        return value

class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)

class UserOut(BaseModel):
    id: int
    name: str
    email: EmailStr
    model_config = ConfigDict(from_attributes=True)

class TripCreate(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    origin: str = Field(default='', max_length=180)
    destination: str = Field(min_length=2, max_length=180)
    start_date: date
    end_date: date
    travelers: int = Field(default=1, ge=1, le=30)
    budget: float = Field(default=0, ge=0)
    travel_type: str = Field(default='solo', max_length=40)
    preferences: str = Field(default='', max_length=2000)
    transport_preference: str = Field(default='Flexible', max_length=60)
    accommodation_preference: str = Field(default='Flexible', max_length=60)
    outbound_duration_hours: float | None = Field(default=None, gt=0, le=240)
    return_duration_hours: float | None = Field(default=None, gt=0, le=240)
    outbound_distance_km: float | None = Field(default=None, gt=0, le=50000)
    return_distance_km: float | None = Field(default=None, gt=0, le=50000)

    @field_validator('budget')
    @classmethod
    def budget_is_finite(cls, value: float) -> float:
        if not isfinite(value):
            raise ValueError('Budget must be a finite amount')
        return value

    @field_validator('outbound_duration_hours', 'return_duration_hours', 'outbound_distance_km', 'return_distance_km')
    @classmethod
    def travel_estimates_are_finite(cls, value: float | None) -> float | None:
        if value is not None and not isfinite(value):
            raise ValueError('Travel estimates must be finite')
        return value

    @field_validator('title', 'origin', 'destination', 'travel_type', 'preferences', 'transport_preference', 'accommodation_preference')
    @classmethod
    def trim_text(cls, value: str) -> str:
        return value.strip()

    @field_validator('title', 'destination')
    @classmethod
    def required_text_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError('This field cannot be blank')
        return value.strip()

    @model_validator(mode='after')
    def validate_dates(self):
        if self.end_date < self.start_date:
            raise ValueError('Return date must be on or after departure')
        if (self.end_date - self.start_date).days > 29:
            raise ValueError('Trips can be at most 30 days long')
        return self

class ExpenseCreate(BaseModel):
    category: str = Field(min_length=2, max_length=40)
    label: str = Field(min_length=1, max_length=180)
    amount: float = Field(ge=0, le=1_000_000_000)
    spent_on: date = Field(default_factory=date.today)

    @field_validator('amount')
    @classmethod
    def amount_is_finite(cls, value: float) -> float:
        if not isfinite(value):
            raise ValueError('Amount must be finite')
        return value

    @field_validator('category', 'label')
    @classmethod
    def trim_expense_text(cls, value: str) -> str:
        value=value.strip()
        if not value:
            raise ValueError('This field cannot be blank')
        return value

    @field_validator('category')
    @classmethod
    def known_category(cls, value: str) -> str:
        allowed={'transportation','accommodation','food','activities','shopping','miscellaneous'}
        if value.casefold() not in allowed:
            raise ValueError('Choose a supported expense category')
        return value.title()

class TripOut(TripCreate):
    id: int
    itinerary: list = []
    created_at: str

class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: int | None = None

    @field_validator('message')
    @classmethod
    def message_not_blank(cls, value: str) -> str:
        value=value.strip()
        if not value:
            raise ValueError('Message cannot be blank')
        return value

class ChatSessionOut(BaseModel):
    id: int
    title: str
    messages: list[dict]

class ProfileUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    @field_validator('name')
    @classmethod
    def trim_name(cls, value: str) -> str:
        value=value.strip()
        if len(value)<2:
            raise ValueError('Name must contain at least two characters')
        return value

class ItineraryDayInput(BaseModel):
    day: int = Field(ge=1, le=30)
    date: date
    morning: str = Field(min_length=3, max_length=1000)
    afternoon: str = Field(min_length=3, max_length=1000)
    evening: str = Field(min_length=3, max_length=1000)
    transport: str = Field(min_length=3, max_length=500)
    estimated_cost: float = Field(ge=0, le=1_000_000_000)
    section: str = Field(default='sightseeing', max_length=40)
    journey: dict | None = None

class ItineraryUpdate(BaseModel):
    days: list[ItineraryDayInput] = Field(min_length=1, max_length=30)

