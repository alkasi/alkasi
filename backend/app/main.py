"""خادم «سولف مع من تحب» — المرحلة ١.

مبادئ الخصوصية المطبّقة هنا:
- السجلات (logs) لا تحتوي أي نص أو صوت أو رقم جوال: فقط المسار ورمز الحالة والمدة.
- ملفات الصوت المرفوعة تبقى في الذاكرة ولا تُكتب على القرص.
- الحذف التلقائي للمحادثات حسب المدة التي يختارها المستخدم.
"""

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from starlette.formparsers import MultiPartParser

from .config import get_settings
from .db import Message, OtpCode, PendingVoiceDeletion, User, init_db, session, utcnow
from .routers import auth, call, me, personas

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("salif")
# مكتبات HTTP تسجّل الروابط كاملة (بمعرّفات الشخصيات والأصوات) — نكتمها
for noisy in ("httpx", "httpx2", "httpcore", "anthropic", "uvicorn.access"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

# أبقِ الملفات المرفوعة في الذاكرة بدل ملفات مؤقتة على القرص
MultiPartParser.spool_max_size = (get_settings().max_voice_upload_mb + 1) * 1024 * 1024
MultiPartParser.max_part_size = MultiPartParser.spool_max_size


def purge_expired(db: Session) -> None:
    """يحذف المحادثات الأقدم من مدة الاحتفاظ لكل مستخدم، والرموز المنتهية."""
    for days in db.scalars(select(User.retention_days).where(User.retention_days.is_not(None)).distinct()):
        users = select(User.id).where(User.retention_days == days)
        db.execute(delete(Message).where(Message.user_id.in_(users),
                                         Message.created_at < utcnow() - timedelta(days=days)))
    db.execute(delete(OtpCode).where(OtpCode.expires_at < utcnow()))
    db.commit()


async def retry_voice_deletions(app: FastAPI, db: Session) -> None:
    for pending in db.scalars(select(PendingVoiceDeletion)).all():
        try:
            if await app.state.voice.delete(pending.voice_id):
                db.delete(pending)
        except Exception:  # noqa: BLE001
            pass
    db.commit()


async def _maintenance_loop(app: FastAPI) -> None:
    while True:
        try:
            with session() as db:
                purge_expired(db)
                await retry_voice_deletions(app, db)
        except Exception:  # noqa: BLE001
            log.exception("maintenance failed")
        await asyncio.sleep(3600)


def create_app(*, llm=None, voice=None, sms=None, database_url: str | None = None,
               background: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db(database_url)
        if app.state.llm is None:
            from .services import ClaudeLLM
            app.state.llm = ClaudeLLM()
        task = asyncio.create_task(_maintenance_loop(app)) if background else None
        yield
        if task:
            task.cancel()

    from .services import ConsoleSms, ElevenLabsVoice

    app = FastAPI(title="Salif API", lifespan=lifespan,
                  docs_url="/docs", redoc_url=None)
    app.state.llm = llm
    app.state.voice = voice or ElevenLabsVoice()
    app.state.sms = sms or ConsoleSms()
    app.state.purge = purge_expired
    app.state.active_calls = set()

    @app.middleware("http")
    async def privacy_safe_logging(request: Request, call_next):
        t0 = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")  # قالب المسار، بدون معرّفات أو استعلام
        log.info("%s %s %s %.0fms", request.method, path, response.status_code,
                 (time.perf_counter() - t0) * 1000)
        return response

    @app.get("/health")
    def health():
        return {"ok": True}

    app.include_router(auth.router)
    app.include_router(personas.router)
    app.include_router(me.router)
    app.include_router(call.router)
    return app


app = create_app()
