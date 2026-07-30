import enum


class GymStatus(str, enum.Enum):
    active = "active"
    suspended = "suspended"


class UserRole(str, enum.Enum):
    super_admin = "super_admin"
    gym_admin = "gym_admin"
    staff = "staff"
    member = "member"


class UserStatus(str, enum.Enum):
    active = "active"
    inactive = "inactive"


class MembershipStatus(str, enum.Enum):
    active = "active"
    expired = "expired"
    cancelled = "cancelled"


class BookingStatus(str, enum.Enum):
    booked = "booked"
    attended = "attended"
    cancelled = "cancelled"
    waitlisted = "waitlisted"


class PaymentStatus(str, enum.Enum):
    pending = "pending"
    succeeded = "succeeded"
    failed = "failed"
    refunded = "refunded"


class PaymentPurpose(str, enum.Enum):
    membership = "membership"
    class_booking = "class"


class NotificationChannel(str, enum.Enum):
    email = "email"
    in_app = "in_app"
    push = "push"


class NotificationStatus(str, enum.Enum):
    pending = "pending"
    sent = "sent"
    failed = "failed"
    read = "read"
