from sqlalchemy import BigInteger, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin, TimestampMixin
from app.models.enums import PaymentPurpose, PaymentStatus


class Payment(Base, TenantMixin, TimestampMixin):
    """A payment record. Amount stored in integer cents; never use floats for money."""

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="usd", nullable=False)
    provider: Mapped[str] = mapped_column(String(50), default="stripe", nullable=False)
    # Unique so webhook handlers can dedupe / stay idempotent.
    provider_ref: Mapped[str | None] = mapped_column(
        String(255), nullable=True, unique=True, index=True
    )
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="payment_status"),
        default=PaymentStatus.pending,
        nullable=False,
    )
    purpose: Mapped[PaymentPurpose] = mapped_column(
        Enum(PaymentPurpose, name="payment_purpose"), nullable=False
    )
    # Points at a membership or booking id depending on `purpose`.
    related_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
