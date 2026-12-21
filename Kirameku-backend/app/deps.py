"""Shared database and authorization dependencies for API routes."""

from fastapi import Depends, HTTPException
from sqlmodel import Session, select

from app.database import get_session
from app.models import User
from app.utils.auth import get_current_user

__all__ = ["get_session", "get_current_user", "get_current_admin"]


def get_current_admin(
    claims: dict = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    if claims.get("admin") is not True:
        raise HTTPException(status_code=403, detail="需要管理员权限")

    user = session.exec(select(User).where(User.username == claims["sub"])).first()
    if user is None or not user.is_admin:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return claims
