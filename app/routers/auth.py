from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..schemas import ChangePasswordIn, LoginIn, TokenOut, UserOut
from ..security import DUMMY_HASH, CurrentUser, RateLimit, create_token, hash_password, require_admin, verify_password

router = APIRouter(prefix="/api/auth", tags=["Authentification"])


@router.post("/login", response_model=TokenOut, dependencies=[Depends(RateLimit(20, 15 * 60))])
def login(body: LoginIn, db: Session = Depends(get_db)):
    """Connexion avec un utilisateur de la table `users` (is_admin = true)."""
    user = db.scalar(select(User).where(func.lower(User.email) == str(body.email).lower()))
    ok = verify_password(body.password, user.hashed_password if user else DUMMY_HASH)
    if not user or not ok:
        raise HTTPException(401, "E-mail ou mot de passe incorrect.")
    if not user.is_admin:
        raise HTTPException(403, "Accès réservé aux administrateurs.")
    return TokenOut(token=create_token(user.id, user.email, user.is_admin), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(current: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, current.id)
    if not user:
        raise HTTPException(401, "Utilisateur introuvable.")
    return user


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordIn, current: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, current.id)
    if not user or not verify_password(body.current_password, user.hashed_password):
        raise HTTPException(401, "Mot de passe actuel incorrect.")
    user.hashed_password = hash_password(body.new_password)
    db.commit()
    return Response(status_code=204)
