from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select

from app.deps import CurrentGymId, CurrentUser, DbSession, require_roles
from app.models.enums import BookingStatus, UserRole
from app.models.gym_class import Booking, ClassSession, GymClass
from app.schemas import (
    BookingCreate,
    BookingOut,
    ClassSessionAvailability,
    ClassSessionCreate,
    ClassSessionOut,
    GymClassCreate,
    GymClassOut,
)

router = APIRouter(prefix="/classes", tags=["classes"])

AdminOnly = Depends(require_roles(UserRole.gym_admin, UserRole.super_admin, UserRole.staff))


def _session_capacity(session: ClassSession, gym_class: GymClass) -> int:
    """Effective capacity: session override wins over the class default."""
    return session.capacity_override if session.capacity_override is not None else gym_class.capacity


def _active_booking_count(db: DbSession, gym_id: int, session_id: int) -> int:
    return (
        db.scalar(
            select(func.count(Booking.id)).where(
                Booking.gym_id == gym_id,
                Booking.session_id == session_id,
                Booking.status.in_([BookingStatus.booked, BookingStatus.attended]),
            )
        )
        or 0
    )


# --------------------------------------------------------------------------- #
# Classes (admin/staff manage)
# --------------------------------------------------------------------------- #
@router.get("", response_model=list[GymClassOut])
def list_classes(gym_id: CurrentGymId, db: DbSession) -> list[GymClass]:
    return list(
        db.scalars(
            select(GymClass).where(GymClass.gym_id == gym_id).order_by(GymClass.id)
        ).all()
    )


@router.post("", response_model=GymClassOut, status_code=status.HTTP_201_CREATED,
             dependencies=[AdminOnly])
def create_class(payload: GymClassCreate, gym_id: CurrentGymId, db: DbSession) -> GymClass:
    gym_class = GymClass(gym_id=gym_id, **payload.model_dump())
    db.add(gym_class)
    db.commit()
    db.refresh(gym_class)
    return gym_class


# --------------------------------------------------------------------------- #
# Sessions
# --------------------------------------------------------------------------- #
@router.post("/sessions", response_model=ClassSessionOut,
             status_code=status.HTTP_201_CREATED, dependencies=[AdminOnly])
def create_session(
    payload: ClassSessionCreate, gym_id: CurrentGymId, db: DbSession
) -> ClassSession:
    if payload.end_time <= payload.start_time:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end_time must be after start_time",
        )
    # The parent class must belong to the caller's gym (tenant guard).
    gym_class = db.scalar(
        select(GymClass).where(
            GymClass.id == payload.class_id, GymClass.gym_id == gym_id
        )
    )
    if gym_class is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")

    session = ClassSession(gym_id=gym_id, **payload.model_dump())
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.get("/sessions", response_model=list[ClassSessionAvailability])
def list_sessions(gym_id: CurrentGymId, db: DbSession) -> list[ClassSessionAvailability]:
    """List upcoming sessions for the caller's gym with live availability."""
    rows = db.execute(
        select(ClassSession, GymClass)
        .join(GymClass, GymClass.id == ClassSession.class_id)
        .where(ClassSession.gym_id == gym_id)
        .order_by(ClassSession.start_time)
    ).all()

    out: list[ClassSessionAvailability] = []
    for session, gym_class in rows:
        capacity = _session_capacity(session, gym_class)
        booked = _active_booking_count(db, gym_id, session.id)
        out.append(
            ClassSessionAvailability(
                id=session.id,
                gym_id=session.gym_id,
                class_id=session.class_id,
                start_time=session.start_time,
                end_time=session.end_time,
                capacity_override=session.capacity_override,
                capacity=capacity,
                booked_count=booked,
                available=max(capacity - booked, 0),
            )
        )
    return out


# --------------------------------------------------------------------------- #
# Bookings (members)
# --------------------------------------------------------------------------- #
@router.post("/bookings", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def book_session(
    payload: BookingCreate, current_user: CurrentUser, db: DbSession
) -> Booking:
    """Book a session. Capacity is enforced atomically; overflow is waitlisted."""
    gym_id = current_user.gym_id

    row = db.execute(
        select(ClassSession, GymClass)
        .join(GymClass, GymClass.id == ClassSession.class_id)
        .where(ClassSession.id == payload.session_id, ClassSession.gym_id == gym_id)
        .with_for_update()  # lock the session row to serialize concurrent bookings
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    session, gym_class = row

    existing = db.scalar(
        select(Booking).where(
            Booking.gym_id == gym_id,
            Booking.session_id == session.id,
            Booking.user_id == current_user.id,
        )
    )
    if existing is not None and existing.status in (
        BookingStatus.booked,
        BookingStatus.attended,
        BookingStatus.waitlisted,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Already booked for this session"
        )

    capacity = _session_capacity(session, gym_class)
    booked = _active_booking_count(db, gym_id, session.id)
    new_status = BookingStatus.booked if booked < capacity else BookingStatus.waitlisted

    if existing is not None:
        # Re-activate a previously cancelled booking.
        existing.status = new_status
        booking = existing
    else:
        booking = Booking(
            gym_id=gym_id,
            session_id=session.id,
            user_id=current_user.id,
            status=new_status,
        )
        db.add(booking)
    db.commit()
    db.refresh(booking)
    return booking


@router.get("/bookings", response_model=list[BookingOut])
def list_my_bookings(current_user: CurrentUser, db: DbSession) -> list[Booking]:
    return list(
        db.scalars(
            select(Booking)
            .where(Booking.gym_id == current_user.gym_id, Booking.user_id == current_user.id)
            .order_by(Booking.id.desc())
        ).all()
    )


@router.delete("/bookings/{booking_id}", response_model=BookingOut)
def cancel_booking(
    booking_id: int, current_user: CurrentUser, db: DbSession
) -> Booking:
    """Cancel own booking and promote the first waitlisted member, if any."""
    booking = db.scalar(
        select(Booking).where(
            Booking.id == booking_id,
            Booking.gym_id == current_user.gym_id,
            Booking.user_id == current_user.id,
        )
    )
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    was_active = booking.status == BookingStatus.booked
    booking.status = BookingStatus.cancelled

    if was_active:
        promote = db.scalar(
            select(Booking)
            .where(
                Booking.gym_id == current_user.gym_id,
                Booking.session_id == booking.session_id,
                Booking.status == BookingStatus.waitlisted,
            )
            .order_by(Booking.id)
            .with_for_update()
        )
        if promote is not None:
            promote.status = BookingStatus.booked
    db.commit()
    db.refresh(booking)
    return booking
