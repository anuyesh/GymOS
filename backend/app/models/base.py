from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class TimestampMixin:
    """Adds created_at / updated_at to every table."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class TenantMixin:
    """Adds the tenant discriminator. EVERY tenant-scoped query MUST filter by gym_id."""

    gym_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("gyms.id", ondelete="CASCADE"), nullable=False, index=True
    )


__all__ = ["Base", "TimestampMixin", "TenantMixin"]
