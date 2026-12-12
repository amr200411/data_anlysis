"""Güvenlik testleri: kimlik doğrulama, yetkilendirme, token bütünlüğü, CSRF, kaba kuvvet, girdi doğrulama."""
from datetime import datetime, timedelta, timezone

import jwt

from app.config import settings
from app.utils import to_csv

H = {"X-Requested-With": "fetch"}


def test_requires_authentication(client):
    assert client.get("/api/reports/kpis").status_code == 401
    assert client.get("/api/contacts").status_code == 401


def test_login_generic_error_no_user_enumeration(client):
    a = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"}, headers=H)
    b = client.post("/api/auth/login", json={"username": "nobody", "password": "wrong"}, headers=H)
    assert a.status_code == b.status_code == 401
    assert a.json()["detail"] == b.json()["detail"]


def test_password_hash_is_bcrypt(client):
    from app.database import SessionLocal
    from app.models import User
    u = SessionLocal().query(User).filter_by(username="admin").first()
    assert u.password_hash.startswith("$2") and "Admin#2026Secure" not in u.password_hash


def test_viewer_cannot_write(client, viewer):
    r = client.post("/api/contacts", json={"name": "Test Co", "is_client": True}, headers=viewer)
    assert r.status_code == 403


def test_non_admin_cannot_read_audit_or_users(client, accountant):
    assert client.get("/api/audit", headers=accountant).status_code == 403
    assert client.get("/api/users", headers=accountant).status_code == 403


def test_tampered_and_forged_tokens_rejected(client, admin):
    token = admin["Authorization"].split()[1]
    head, body, sig = token.split(".")
    tampered = f"{head}.{body}.{sig[:-2]}AA"
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401
    forged = jwt.encode({"sub": "admin", "role": "admin", "exp": datetime.now(timezone.utc) + timedelta(hours=1),
                         "iss": settings.JWT_ISSUER, "aud": settings.JWT_AUDIENCE, "jti": "x"},
                        "attacker-secret-" + "y" * 40, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    unsigned = jwt.encode({"sub": "admin", "exp": 9999999999}, None, algorithm="none")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {unsigned}"}).status_code == 401


def test_expired_token_rejected(client):
    now = datetime.now(timezone.utc)
    expired = jwt.encode({"sub": "admin", "role": "admin", "iat": now - timedelta(hours=2),
                          "exp": now - timedelta(hours=1), "iss": settings.JWT_ISSUER,
                          "aud": settings.JWT_AUDIENCE, "jti": "old"}, settings.JWT_SECRET, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_logout_revokes_token(client):
    from tests.conftest import token_for
    h = token_for(client, "izleyici")
    assert client.get("/api/auth/me", headers=h).status_code == 200
    assert client.post("/api/auth/logout", headers=h).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_cookie_is_httponly_strict_and_csrf_enforced(client):
    r = client.post("/api/auth/login", json={"username": "muhasebe", "password": "Muhasebe#2026"}, headers=H)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    # Çerezle yapılan, özel başlıksız durum değiştiren istek reddedilir
    r = client.post("/api/contacts", json={"name": "CSRF Co", "is_client": True})
    assert r.status_code == 403
    r = client.post("/api/contacts", json={"name": "CSRF Co", "is_client": True}, headers=H)
    assert r.status_code == 201


def test_account_lockout_after_failed_attempts(client, admin):
    client.post("/api/users", json={"username": "kurban", "password": "Kurban#20261", "role": "viewer"}, headers=admin)
    for _ in range(5):
        client.post("/api/auth/login", json={"username": "kurban", "password": "bad"}, headers=H)
    r = client.post("/api/auth/login", json={"username": "kurban", "password": "Kurban#20261"}, headers=H)
    assert r.status_code == 423
    log = client.get("/api/audit", headers=admin).json()
    assert any(e["action"] == "login_blocked" and e["username"] == "kurban" for e in log)


def test_rate_limit_on_login(client):
    codes = [client.post("/api/auth/login", json={"username": "x" * 5, "password": "p"}, headers=H).status_code
             for _ in range(12)]
    assert 429 in codes


def test_weak_password_rejected(client, admin):
    r = client.post("/api/users", json={"username": "zayif", "password": "123456", "role": "viewer"}, headers=admin)
    assert r.status_code == 400


def test_input_validation_and_mass_assignment(client, accountant):
    # Bilinmeyen alan (ör. id veya role) reddedilir
    r = client.post("/api/contacts", json={"name": "X Co", "id": 1, "is_admin": True}, headers=accountant)
    assert r.status_code == 422
    # Negatif tutar reddedilir
    r = client.post("/api/payments", json={"party_id": 1, "kind": "client_receipt", "payment_date": "2026-11-01",
                                           "method": "cash", "amount_original": -5}, headers=accountant)
    assert r.status_code == 422
    # SQL enjeksiyonu denemesi kullanıcı adı desenine takılır
    r = client.post("/api/auth/login", json={"username": "admin' OR '1'='1", "password": "x"}, headers=H)
    assert r.status_code == 422


def test_security_headers(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in r.headers["content-security-policy"]


def test_csv_formula_injection_neutralised():
    out = to_csv([{"name": "=HYPERLINK(\"http://evil\")", "v": 1}])
    assert "'=HYPERLINK" in out


def test_writes_are_audited(client, accountant, admin):
    client.post("/api/contacts", json={"name": "Audit Co", "is_client": True}, headers=accountant)
    log = client.get("/api/audit", headers=admin).json()
    assert any(e["action"] == "create" and e["entity"] == "party" and e["detail"] == "Audit Co" for e in log)
