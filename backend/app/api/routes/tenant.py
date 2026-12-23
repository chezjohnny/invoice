from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session, joinedload

from app.api import crud
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.tenant import TenantProfile, User
from app.schemas.tenant import TenantProfileResponse, TenantProfileUpdate
from app.services.logo import LogoError, normalize_logo

router = APIRouter(prefix="/tenant", tags=["tenant"])


@router.get("/profile", response_model=TenantProfileResponse)
def get_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenantProfile:
    return crud.get_profile(db, current_user.tenant_id)


@router.put("/profile", response_model=TenantProfileResponse)
def update_profile(
    body: TenantProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenantProfile:
    profile = crud.get_profile(db, current_user.tenant_id, joinedload(TenantProfile.tenant))

    for field, value in body.model_dump().items():
        setattr(profile, field, value)
    # Keep the tenant label aligned with the legal name printed on invoices.
    profile.tenant.name = profile.company_name

    db.commit()
    # Not redundant despite expire_on_commit=False: re-reading applies the
    # column scale (Numeric(5, 4)), so this response matches a later GET.
    db.refresh(profile)
    return profile


@router.get("/profile/logo", response_class=Response)
def get_logo(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    logo = crud.get_profile(db, current_user.tenant_id).logo
    if logo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No logo")
    return Response(logo, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.put("/profile/logo", response_model=TenantProfileResponse)
def upload_logo(
    # The image itself as the request body: PNG, JPEG or WebP.
    logo: Annotated[bytes, Body(media_type="image/png")],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenantProfile:
    profile = crud.get_profile(db, current_user.tenant_id)
    try:
        profile.logo = normalize_logo(logo)
    except LogoError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.commit()
    return profile


@router.delete("/profile/logo", response_model=TenantProfileResponse)
def delete_logo(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenantProfile:
    profile = crud.get_profile(db, current_user.tenant_id)
    profile.logo = None
    db.commit()
    return profile
