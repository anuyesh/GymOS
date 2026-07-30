from fastapi import APIRouter, Header, HTTPException, Request, status
from sqlalchemy import select

from app.core.config import settings
from app.deps import CurrentUser, DbSession
from app.models.enums import (
    BookingStatus,
    MembershipStatus,
    PaymentPurpose,
    PaymentStatus,
)
from app.models.gym_class import Booking
from app.models.membership import Membership, MembershipPlan
from app.models.payment import Payment
from app.schemas import (
    PaymentIntentRequest,
    PaymentIntentResponse,
    PaymentOut,
)
from app.services import payments as payment_service

router = APIRouter(prefix="/payments", tags=["payments"])


def _resolve_amount(
    db: DbSession, gym_id: int, user_id: int, purpose: PaymentPurpose, related_id: int
) -> tuple[int, str]:
    """Resolve the amount to charge from the tenant-scoped related record."""
    if purpose == PaymentPurpose.membership:
        row = db.execute(
            select(Membership, MembershipPlan)
            .join(MembershipPlan, MembershipPlan.id == Membership.plan_id)
            .where(
                Membership.id == related_id,
                Membership.gym_id == gym_id,
                Membership.user_id == user_id,
            )
        ).first()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found")
        _, plan = row
        return plan.price_cents, plan.currency

    # class booking
    booking = db.scalar(
        select(Booking).where(
            Booking.id == related_id,
            Booking.gym_id == gym_id,
            Booking.user_id == user_id,
        )
    )
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    # A per-class drop-in price could live on the class; using default here.
    return 0, settings.DEFAULT_CURRENCY


@router.post("/intent", response_model=PaymentIntentResponse,
             status_code=status.HTTP_201_CREATED)
def create_payment_intent(
    payload: PaymentIntentRequest, current_user: CurrentUser, db: DbSession
) -> PaymentIntentResponse:
    """Create a pending payment + provider intent for a membership or booking."""
    gym_id = current_user.gym_id
    amount_cents, currency = _resolve_amount(
        db, gym_id, current_user.id, payload.purpose, payload.related_id
    )

    intent = payment_service.create_intent(
        amount_cents,
        currency,
        metadata={"gym_id": gym_id, "user_id": current_user.id},
    )

    payment = Payment(
        gym_id=gym_id,
        user_id=current_user.id,
        amount_cents=amount_cents,
        currency=currency,
        provider="stripe",
        provider_ref=intent.provider_ref,
        status=PaymentStatus.pending,
        purpose=payload.purpose,
        related_id=payload.related_id,
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    return PaymentIntentResponse(
        payment_id=payment.id,
        provider_ref=payment.provider_ref,
        client_secret=intent.client_secret,
        amount_cents=payment.amount_cents,
        currency=payment.currency,
        status=payment.status,
    )


@router.get("", response_model=list[PaymentOut])
def list_my_payments(current_user: CurrentUser, db: DbSession) -> list[Payment]:
    return list(
        db.scalars(
            select(Payment)
            .where(Payment.gym_id == current_user.gym_id, Payment.user_id == current_user.id)
            .order_by(Payment.id.desc())
        ).all()
    )


def _fulfill(db: DbSession, payment: Payment) -> None:
    """Activate the thing the payment was for. Runs only on a verified success."""
    if payment.purpose == PaymentPurpose.membership and payment.related_id:
        membership = db.scalar(
            select(Membership).where(
                Membership.id == payment.related_id, Membership.gym_id == payment.gym_id
            )
        )
        if membership is not None:
            membership.status = MembershipStatus.active
    elif payment.purpose == PaymentPurpose.class_booking and payment.related_id:
        booking = db.scalar(
            select(Booking).where(
                Booking.id == payment.related_id, Booking.gym_id == payment.gym_id
            )
        )
        if booking is not None and booking.status == BookingStatus.waitlisted:
            booking.status = BookingStatus.booked


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def payment_webhook(
    request: Request,
    db: DbSession,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
) -> dict:
    """Provider webhook. Verifies the signature and fulfills on success.

    Idempotent: fulfillment happens only on the first transition to `succeeded`,
    deduped by the unique `provider_ref`.
    """
    raw = await request.body()
    try:
        event = payment_service.verify_webhook(raw, stripe_signature or "")
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid signature")

    event_type = event.get("type")
    data = event.get("data", {}).get("object", {})
    provider_ref = data.get("id")
    if not provider_ref:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing intent id")

    # Look up by provider_ref only (webhooks are unauthenticated, but the ref is
    # a server-issued secret tied to a specific tenant's payment row).
    payment = db.scalar(select(Payment).where(Payment.provider_ref == provider_ref))
    if payment is None:
        # Unknown ref: acknowledge so the provider stops retrying.
        return {"status": "ignored"}

    if event_type == "payment_intent.succeeded":
        if payment.status != PaymentStatus.succeeded:  # idempotency guard
            payment.status = PaymentStatus.succeeded
            _fulfill(db, payment)
            db.commit()
        return {"status": "ok"}

    if event_type == "payment_intent.payment_failed":
        if payment.status == PaymentStatus.pending:
            payment.status = PaymentStatus.failed
            db.commit()
        return {"status": "ok"}

    return {"status": "ignored"}
