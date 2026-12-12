"""Kimlik doğrulama ve yetkilendirme:
- bcrypt ile parola özetleme (parolalar asla düz metin saklanmaz)
- Süreli JWT (iss/aud/jti doğrulamalı), HttpOnly + SameSite=Strict çerez veya Bearer başlığı
- Rol tabanlı erişim (admin / accountant / viewer)
- Kaba kuvvet koruması: hesap kilitleme + IP bazlı hız sınırı
- Çıkışta token iptali (jti kara liste)
- Tüm hassas işlemler için denetim kaydı (audit log)"""
import re
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import utcnow, AuditLog, RevokedToken, User

COOKIE_NAME = "access_token"
_PW_RULE = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{10,128}$")
# Kullanıcı yokken de bcrypt çalıştırmak için sahte özet (zamanlama saldırısıyla kullanıcı keşfini önler)
_DUMMY_HASH = bcrypt.hashpw(b"dummy-password-for-timing", bcrypt.gensalt()).decode()


# ---------------------------------------------------------------- parola
def validate_password_strength(pw: str) -> None:
    if not _PW_RULE.match(pw):
        raise HTTPException(400, "Parola en az 10 karakter olmalı; büyük harf, küçük harf ve rakam içermeli")


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt(rounds=12)).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


# ---------------------------------------------------------------- JWT
def create_token(user: User) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=settings.ACCESS_TOKEN_MINUTES)
    payload = {"sub": user.username, "role": user.role, "iat": now, "nbf": now, "exp": exp,
               "iss": settings.JWT_ISSUER, "aud": settings.JWT_AUDIENCE, "jti": uuid.uuid4().hex}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM), exp


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM],
                      audience=settings.JWT_AUDIENCE, issuer=settings.JWT_ISSUER,
                      options={"require": ["exp", "sub", "jti", "iss", "aud"]})


def _extract_token(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get(COOKIE_NAME)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Oturum geçersiz veya süresi dolmuş",
                                 headers={"WWW-Authenticate": "Bearer"})
    token = _extract_token(request)
    if not token:
        raise unauthorized
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise unauthorized
    if db.get(RevokedToken, payload["jti"]):
        raise unauthorized
    user = db.query(User).filter_by(username=payload["sub"]).first()
    if not user or not user.is_active:
        raise unauthorized
    request.state.user = user
    request.state.token_payload = payload
    return user


def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Bu işlem için yetkiniz yok")
        return user
    return checker


can_read = get_current_user
can_write = require_roles("admin", "accountant")
admin_only = require_roles("admin")


def revoke_token(db: Session, payload: dict) -> None:
    exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc).replace(tzinfo=None)
    db.merge(RevokedToken(jti=payload["jti"], expires_at=exp))
    db.query(RevokedToken).filter(RevokedToken.expires_at < utcnow()).delete()
    db.commit()


# ---------------------------------------------------------------- hız sınırı
class RateLimiter:
    """Basit kayan pencere: belirli IP'den pencere içinde en fazla N istek."""

    def __init__(self, limit: int, window_s: int):
        self.limit, self.window = limit, window_s
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Çok fazla deneme, lütfen bekleyin")
        q.append(now)


login_limiter = RateLimiter(limit=10, window_s=60)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "?"


# ---------------------------------------------------------------- denetim kaydı
def audit(db: Session, request: Request | None, action: str, entity: str = "", entity_id="",
          detail: str = "", success: bool = True, username: str | None = None) -> None:
    if username is None:
        user = getattr(request.state, "user", None) if request else None
        username = user.username if user else "-"
    db.add(AuditLog(username=username, action=action, entity=entity, entity_id=str(entity_id),
                    detail=detail[:2000], ip=client_ip(request) if request else "", success=success))
    db.commit()
