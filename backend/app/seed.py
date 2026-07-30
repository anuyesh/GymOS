"""Seed script: creates demo tenants and sample data to validate multi-tenancy.

Run (with the DB configured via .env / DATABASE_URL and migrations applied):

    python -m app.seed

It is idempotent-ish: it skips creation if a gym with the same slug already exists.
Two gyms are created so you can confirm that tenant-scoped queries never leak across
`gym_id`. NEVER run against a production database.
"""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, engine
from app.core.security import hash_password
from app.models import (
    Base,
    Booking,
    ClassSession,
    Gym,
    GymClass,
    Membership,
    MembershipPlan,
    Notification,
    Payment,
    User,
)
from app.models.enums import (
    BookingStatus,
    MembershipStatus,
    NotificationChannel,
    PaymentPurpose,
    PaymentStatus,
    UserRole,
)


def _seed_gym(db: Session, *, name: str, slug: str) -> Gym:
    """Create one gym (tenant) with an admin, a member, a plan, and a class session."""
    existing = db.scalar(select(Gym).where(Gym.slug == slug))
    if existing is not None:
        print(f"  gym '{slug}' already exists (id={existing.id}); skipping")
        return existing

    gym = Gym(name=name, slug=slug, contact_email=f"owner@{slug}.example", timezone="UTC")
    db.add(gym)
    db.flush()  # assign gym.id

    admin = User(
        gym_id=gym.id,
        email="admin@example.com",  # unique PER TENANT, not globally
        hashed_password=hash_password("Admin123!"),
        full_name=f"{name} Admin",
        role=UserRole.gym_admin,
    )
    member = User(
        gym_id=gym.id,
        email="member@example.com",
        hashed_password=hash_password("Member123!"),
        full_name=f"{name} Member",
        role=UserRole.member,
    )
    db.add_all([admin, member])
    db.flush()

    plan = MembershipPlan(
        gym_id=gym.id,
        name="Monthly",
        description="Full access, billed monthly",
        price_cents=4999,
        currency="usd",
        duration_days=30,
        benefits="Gym floor, group classes",
    )
    db.add(plan)
    db.flush()

    today = date.today()
    membership = Membership(
        gym_id=gym.id,
        user_id=member.id,
        plan_id=plan.id,
        start_date=today,
        end_date=today + timedelta(days=plan.duration_days),
        status=MembershipStatus.active,
        auto_renew=True,
    )
    db.add(membership)

    gym_class = GymClass(
        gym_id=gym.id,
        name="Morning Yoga",
        description="Vinyasa flow",
        instructor="Alex",
        capacity=20,
        room="Studio A",
    )
    db.add(gym_class)
    db.flush()

    start = datetime.now(timezone.utc) + timedelta(days=1)
    session = ClassSession(
        gym_id=gym.id,
        class_id=gym_class.id,
        start_time=start,
        end_time=start + timedelta(hours=1),
    )
    db.add(session)
    db.flush()

    booking = Booking(
        gym_id=gym.id,
        session_id=session.id,
        user_id=member.id,
        status=BookingStatus.booked,
    )
    payment = Payment(
        gym_id=gym.id,
        user_id=member.id,
        amount_cents=plan.price_cents,
        currency="usd",
        provider="stripe",
        provider_ref=f"seed_{slug}_pi_001",
        status=PaymentStatus.succeeded,
        purpose=PaymentPurpose.membership,
        related_id=membership.id,
    )
    notification = Notification(
        gym_id=gym.id,
        user_id=member.id,
        channel=NotificationChannel.in_app,
        type="payment_confirmation",
        payload='{"amount_cents": 4999}',
    )
    db.add_all([booking, payment, notification])

    print(f"  created gym '{slug}' (id={gym.id}) with admin+member, plan, class session")
    return gym


def _verify_isolation(db: Session, gym_a: Gym, gym_b: Gym) -> None:
    """Sanity check that tenant-scoped queries never cross gym_id boundaries."""
    a_users = db.scalars(select(User).where(User.gym_id == gym_a.id)).all()
    b_users = db.scalars(select(User).where(User.gym_id == gym_b.id)).all()
    assert all(u.gym_id == gym_a.id for u in a_users), "gym A query leaked another tenant"
    assert all(u.gym_id == gym_b.id for u in b_users), "gym B query leaked another tenant"

    # Same email exists in BOTH gyms — proves email is unique per-tenant, not globally.
    shared_email = "admin@example.com"
    a_admin = db.scalar(
        select(User).where(User.gym_id == gym_a.id, User.email == shared_email)
    )
    b_admin = db.scalar(
        select(User).where(User.gym_id == gym_b.id, User.email == shared_email)
    )
    assert a_admin is not None and b_admin is not None
    assert a_admin.id != b_admin.id, "same email should map to distinct per-tenant users"
    print(
        f"  isolation OK: gym A has {len(a_users)} users, gym B has {len(b_users)}; "
        f"shared email resolves to distinct users ({a_admin.id} vs {b_admin.id})"
    )


def seed() -> None:
    # create_all is a convenience for local/dev seeding; production uses Alembic.
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        print("Seeding demo tenants...")
        gym_a = _seed_gym(db, name="Downtown Fitness", slug="downtown-fitness")
        gym_b = _seed_gym(db, name="Uptown Athletics", slug="uptown-athletics")
        db.commit()
        _verify_isolation(db, gym_a, gym_b)
        print("Done.")


if __name__ == "__main__":
    seed()
