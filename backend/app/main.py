"""Akıllı Lojistik, Ticaret ve Finansal Analiz Yönetim Platformu — API giriş noktası."""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .database import Base, engine
from .routers import auth, business, reports

log = logging.getLogger("app")
Base.metadata.create_all(engine)

app = FastAPI(title="Akıllı Lojistik ve Finans Platformu", version="1.0.0",
              docs_url="/docs" if settings.ENABLE_DOCS else None, redoc_url=None,
              openapi_url="/openapi.json" if settings.ENABLE_DOCS else None)

app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH"], allow_headers=["Content-Type", "Authorization",
                                                                                 "X-Requested-With"])

MAX_BODY = 1_000_000
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    # 1) İstek boyutu sınırı (DoS'a karşı)
    if int(request.headers.get("content-length") or 0) > MAX_BODY:
        return JSONResponse({"detail": "İstek çok büyük"}, status_code=413)
    # 2) CSRF koruması: çerezle kimlik doğrulanan durum değiştiren isteklerde özel başlık zorunlu.
    #    Tarayıcı başka bir siteden bu başlığı CORS ön kontrolü olmadan gönderemez.
    if (request.method in UNSAFE and request.url.path.startswith("/api/")
            and "authorization" not in request.headers
            and request.headers.get("x-requested-with") != "fetch"):
        return JSONResponse({"detail": "CSRF koruması: X-Requested-With başlığı eksik"}, status_code=403)
    response = await call_next(request)
    # 3) Güvenlik başlıkları
    h = response.headers
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "no-referrer"
    h["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    if not request.url.path.startswith("/docs"):
        h["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    if settings.COOKIE_SECURE:
        h["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    if request.url.path.startswith("/api/"):
        h["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    # Girdinin kendisini geri yansıtmadan alan bazlı hata döndür
    errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "msg": e["msg"]} for e in exc.errors()]
    return JSONResponse({"detail": "Geçersiz veri", "errors": errors}, status_code=422)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    # İç hata ayrıntıları (yığın izi, SQL) istemciye sızdırılmaz, yalnızca sunucuda loglanır
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Sunucu hatası"}, status_code=500)


app.include_router(auth.router)
app.include_router(business.router)
app.include_router(reports.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
