from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import AuditLog, User, utcnow
from ..schemas import LoginIn, PasswordChangeIn, UserCreate, UserUpdate
from ..security import (_DUMMY_HASH, COOKIE_NAME, admin_only, audit, client_ip, create_token,
                        get_current_user, hash_password, login_limiter, revoke_token,
                        validate_password_strength, verify_password)
from ..utils import clean

router = APIRouter(prefix="/api", tags=["auth"])


def user_out(u: User) -> dict:
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role,
            "is_active": u.is_active, "locked": bool(u.locked_until and u.locked_until > utcnow()),
            "failed_attempts": u.failed_attempts, "created_at": u.created_at.isoformat()}


@router.post("/auth/login")
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    login_limiter.check(client_ip(request))
    user = db.query(User).filter_by(username=data.username).first()
    generic = HTTPException(401, "Kullanıcı adı veya parola hatalı")  # kullanıcı keşfini engelleyen genel mesaj
    if user is None:
        verify_password(data.password, _DUMMY_HASH)
        audit(db, request, "login_failed", "user", data.username, "unknown user", False, username=data.username)
        raise generic
    if user.locked_until and user.locked_until > utcnow():
        audit(db, request, "login_blocked", "user", user.id, "account locked", False, username=user.username)
        raise HTTPException(423, "Hesap çok fazla hatalı deneme nedeniyle geçici olarak kilitlendi")
    if not user.is_active or not verify_password(data.password, user.password_hash):
        user.failed_attempts += 1
        detail = f"attempt {user.failed_attempts}"
        if user.failed_attempts >= settings.MAX_FAILED_LOGINS:
            user.locked_until = utcnow() + timedelta(minutes=settings.LOCKOUT_MINUTES)
            user.failed_attempts = 0
            detail += " -> locked"
        db.commit()
        audit(db, request, "login_failed", "user", user.id, detail, False, username=user.username)
        raise generic
    user.failed_attempts, user.locked_until = 0, None
    db.commit()
    token, exp = create_token(user)
    response.set_cookie(COOKIE_NAME, token, httponly=True, secure=settings.COOKIE_SECURE, samesite="strict",
                        max_age=settings.ACCESS_TOKEN_MINUTES * 60, path="/")
    audit(db, request, "login", "user", user.id, username=user.username)
    return {"access_token": token, "token_type": "bearer", "expires_at": exp.isoformat(), "user": user_out(user)}


@router.post("/auth/logout")
def logout(request: Request, response: Response, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    revoke_token(db, request.state.token_payload)
    response.delete_cookie(COOKIE_NAME, path="/")
    audit(db, request, "logout", "user", user.id)
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@router.post("/auth/change-password")
def change_password(data: PasswordChangeIn, request: Request, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if not verify_password(data.current_password, user.password_hash):
        audit(db, request, "password_change_failed", "user", user.id, success=False)
        raise HTTPException(400, "Mevcut parola hatalı")
    validate_password_strength(data.new_password)
    user.password_hash = hash_password(data.new_password)
    db.commit()
    revoke_token(db, request.state.token_payload)  # parola değişince oturum yenilenmeli
    audit(db, request, "password_changed", "user", user.id)
    return {"ok": True}


# ---------------------------------------------------------------- kullanıcı yönetimi (admin)
@router.get("/users", dependencies=[Depends(admin_only)])
def list_users(db: Session = Depends(get_db)):
    return [user_out(u) for u in db.query(User).order_by(User.id)]


@router.post("/users")
def create_user(data: UserCreate, request: Request, _: User = Depends(admin_only), db: Session = Depends(get_db)):
    if db.query(User).filter_by(username=data.username).first():
        raise HTTPException(409, "Bu kullanıcı adı zaten var")
    validate_password_strength(data.password)
    u = User(username=data.username, full_name=data.full_name, role=data.role, password_hash=hash_password(data.password))
    db.add(u)
    db.commit()
    audit(db, request, "user_created", "user", u.id, f"role={u.role}")
    return user_out(u)


@router.patch("/users/{user_id}")
def update_user(user_id: int, data: UserUpdate, request: Request, admin: User = Depends(admin_only),
                db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "Kullanıcı bulunamadı")
    if u.id == admin.id and (data.role not in (None, "admin") or data.is_active is False):
        raise HTTPException(400, "Kendi yönetici yetkinizi kaldıramazsınız")
    changes = data.model_dump(exclude_none=True)
    if data.role is not None:
        u.role = data.role
    if data.is_active is not None:
        u.is_active = data.is_active
    if data.full_name is not None:
        u.full_name = data.full_name
    if data.unlock:
        u.locked_until, u.failed_attempts = None, 0
    db.commit()
    audit(db, request, "user_updated", "user", u.id, str(changes))
    return user_out(u)


@router.get("/audit", dependencies=[Depends(admin_only)])
def audit_log(limit: int = 300, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 2000))
    rows = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(limit).all()
    return clean([{"id": r.id, "ts": r.ts, "username": r.username, "action": r.action, "entity": r.entity,
                   "entity_id": r.entity_id, "detail": r.detail, "ip": r.ip, "success": r.success} for r in rows])
