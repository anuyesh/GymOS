from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import (
    BookingStatus,
    MembershipStatus,
    PaymentPurpose,
    PaymentStatus,
    UserRole,
)


class ORMModel(BaseModel):
    """Base for response schemas read from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Auth
# --------------------------------------------------------------------------- #
class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class SignupRequest(BaseModel):
    """Onboards a NEW gym (tenant) together with its first admin user."""

    gym_name: str = Field(min_length=1, max_length=255)
    gym_slug: str = Field(min_length=1, max_length=120, pattern=r"^[a-z0-9-]+$")
    admin_email: EmailStr
    admin_password: str = Field(min_length=8, max_length=128)
    admin_full_name: str = Field(min_length=1, max_length=255)


class LoginRequest(BaseModel):
    """Tenant-scoped login: the same email may exist across gyms."""

    gym_slug: str
    email: EmailStr
    password: str


# --------------------------------------------------------------------------- #
# Users
# --------------------------------------------------------------------------- #
class UserOut(ORMModel):
    id: int
    gym_id: int
    email: EmailStr
    full_name: str
    role: UserRole
    phone: str | None = None


# --------------------------------------------------------------------------- #
# Membership plans
# --------------------------------------------------------------------------- #
class MembershipPlanCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=1000)
    price_cents: int = Field(ge=0, description="Amount in the smallest currency unit")
    currency: str = Field(default="usd", min_length=3, max_length=3)
    duration_days: int = Field(gt=0)
    benefits: str | None = Field(default=None, max_length=2000)
    active: bool = True


class MembershipPlanOut(ORMModel):
    id: int
    gym_id: int
    name: str
    description: str | None
    price_cents: int
    currency: str
    duration_days: int
    benefits: str | None
    active: bool


# --------------------------------------------------------------------------- #
# Memberships
# --------------------------------------------------------------------------- #
class MembershipPurchase(BaseModel):
    plan_id: int
    auto_renew: bool = False


class MembershipOut(ORMModel):
    id: int
    gym_id: int
    user_id: int
    plan_id: int
    start_date: date
    end_date: date
    status: MembershipStatus
    auto_renew: bool
    created_at: datetime


# --------------------------------------------------------------------------- #
# Classes & sessions
# --------------------------------------------------------------------------- #
class GymClassCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=1000)
    instructor: str | None = Field(default=None, max_length=255)
    capacity: int = Field(ge=0)
    room: str | None = Field(default=None, max_length=120)


class GymClassOut(ORMModel):
    id: int
    gym_id: int
    name: str
    description: str | None
    instructor: str | None
    capacity: int
    room: str | None


class ClassSessionCreate(BaseModel):
    class_id: int
    start_time: datetime
    end_time: datetime
    capacity_override: int | None = Field(default=None, ge=0)


class ClassSessionOut(ORMModel):
    id: int
    gym_id: int
    class_id: int
    start_time: datetime
    end_time: datetime
    capacity_override: int | None


class ClassSessionAvailability(ClassSessionOut):
    capacity: int
    booked_count: int
    available: int


# --------------------------------------------------------------------------- #
# Bookings
# --------------------------------------------------------------------------- #
class BookingCreate(BaseModel):
    session_id: int


class BookingOut(ORMModel):
    id: int
    gym_id: int
    session_id: int
    user_id: int
    status: BookingStatus
    created_at: datetime


# --------------------------------------------------------------------------- #
# Payments
# --------------------------------------------------------------------------- #
class PaymentIntentRequest(BaseModel):
    purpose: PaymentPurpose
    related_id: int = Field(description="Membership id or booking id, per purpose")


class PaymentIntentResponse(BaseModel):
    payment_id: int
    provider_ref: str
    client_secret: str
    amount_cents: int
    currency: str
    status: PaymentStatus


class PaymentOut(ORMModel):
    id: int
    gym_id: int
    user_id: int
    amount_cents: int
    currency: str
    provider: str
    provider_ref: str | None
    status: PaymentStatus
    purpose: PaymentPurpose
    related_id: int | None
    created_at: datetime
