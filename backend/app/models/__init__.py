"""SQLAlchemy models. Importing this package registers every model on Base.metadata."""

from app.core.database import Base
from app.models.gym import Gym
from app.models.gym_class import Booking, ClassSession, GymClass
from app.models.membership import Membership, MembershipPlan
from app.models.notification import Notification
from app.models.payment import Payment
from app.models.user import User

__all__ = [
    "Base",
    "Gym",
    "User",
    "MembershipPlan",
    "Membership",
    "GymClass",
    "ClassSession",
    "Booking",
    "Payment",
    "Notification",
]
