from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.deps import CurrentGymId, CurrentUser, DbSession, require_roles
from app.models.enums import MembershipStatus, UserRole
from app.models.membership import Membership, MembershipPlan
from app.schemas import (
    MembershipOut,
    MembershipPlanCreate,
    MembershipPlanOut,
    MembershipPurchase,
)

router = APIRouter(prefix="/memberships", tags=["memberships"])

AdminOnly = Depends(require_roles(UserRole.gym_admin, UserRole.super_admin))


# --------------------------------------------------------------------------- #
# Plans
# --------------------------------------------------------------------------- #
@router.get("/plans", response_model=list[MembershipPlanOut])
def list_plans(gym_id: CurrentGymId, db: DbSession) -> list[MembershipPlan]:
    """List plans for the caller's gym only."""
    return list(
        db.scalars(
            select(MembershipPlan)
            .where(MembershipPlan.gym_id == gym_id)
            .order_by(MembershipPlan.id)
        ).all()
    )


@router.post(
    "/plans",
    response_model=MembershipPlanOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[AdminOnly],
)
def create_plan(
    payload: MembershipPlanCreate, gym_id: CurrentGymId, db: DbSession
) -> MembershipPlan:
    """Create a plan scoped to the caller's gym (admins only)."""
    plan = MembershipPlan(gym_id=gym_id, **payload.model_dump())
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


# --------------------------------------------------------------------------- #
# Memberships
# --------------------------------------------------------------------------- #
@router.get("", response_model=list[MembershipOut])
def list_my_memberships(
    current_user: CurrentUser, db: DbSession
) -> list[Membership]:
    """Return the authenticated member's own memberships (tenant + user scoped)."""
    return list(
        db.scalars(
            select(Membership)
            .where(
                Membership.gym_id == current_user.gym_id,
                Membership.user_id == current_user.id,
            )
            .order_by(Membership.id.desc())
        ).all()
    )


@router.post("/purchase", response_model=MembershipOut, status_code=status.HTTP_201_CREATED)
def purchase_membership(
    payload: MembershipPurchase, current_user: CurrentUser, db: DbSession
) -> Membership:
    """Purchase a membership. The plan must belong to the caller's gym.

    NOTE: this records the membership as active for scaffolding purposes. In production
    activation should happen only after a verified payment webhook (see instructions).
    """
    plan = db.scalar(
        select(MembershipPlan).where(
            MembershipPlan.id == payload.plan_id,
            MembershipPlan.gym_id == current_user.gym_id,  # tenant guard
        )
    )
    # 404 (not 403) so we don't leak existence of another tenant's plan.
    if plan is None or not plan.active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found"
        )

    today = date.today()
    membership = Membership(
        gym_id=current_user.gym_id,
        user_id=current_user.id,
        plan_id=plan.id,
        start_date=today,
        end_date=today + timedelta(days=plan.duration_days),
        status=MembershipStatus.active,
        auto_renew=payload.auto_renew,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return membership
