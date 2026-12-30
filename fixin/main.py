"""Fixin API, served on loopback by default."""
from contextlib import asynccontextmanager
import os

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__, attachments, auth, dictation, extraction, intake, models, workflow
from .db import Base, ROOT, engine, get_db
from .diagnose import Question, diagnose
from .library import DATA, DOCUMENTS, has_manual, load_json, load_sources, sources, statistics


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        load_sources(db)
    yield
    engine.dispose()


app = FastAPI(title="Fixin", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"] +
                   [x for x in os.getenv("FIXIN_EXTRA_HOSTS", "").split(",") if x])
for module in (auth, workflow, attachments, extraction, intake, dictation):
    app.include_router(module.router)

manual_text = load_json(DATA / "manual-text.json") if (DATA / "manual-text.json").exists() else {}


@app.middleware("http")
async def protect(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD"}:
        if origin and origin != f"{request.url.scheme}://{request.url.netloc}":
            return JSONResponse({"detail": "请求来源不符。"}, 403)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "不允许跨站写入。"}, 403)
        length = request.headers.get("content-length", "")
        if (len(request.headers.getlist("content-length")) != 1 or not length.isascii()
                or not length.isdigit() or len(length) > 10 or int(length) > 6 * 1024 * 1024):
            return JSONResponse({"detail": "请检查请求大小。"}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "microphone=(self)"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'; "
            "form-action 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'"
        )
    return response


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    return JSONResponse({"detail": "输入格式或长度不符合要求，请检查必填字段。"}, 422)


@app.get("/api/info")
def info(user=Depends(auth.optional_user), db: Session = Depends(get_db)):
    return {"name": "Fixin", "version": __version__, "llm": models.info(), "counts": statistics(sources(db, user is not None)),
            "pages": {key: len(pages) for key, pages in manual_text.items() if pages and has_manual(key)}}


@app.get("/api/library")
def library(user=Depends(auth.optional_user), db: Session = Depends(get_db)):
    return {"records": sources(db, user is not None)}


@app.get("/api/manuals/search")
def search_pages(q: str = Query(min_length=2, max_length=100), instrument: str = ""):
    query = q.strip().casefold()
    if len(query) < 2:
        return {"matches": []}
    matches = []
    for device, pages in manual_text.items():
        if not has_manual(device) or (instrument and DOCUMENTS[device] != instrument):
            continue
        for number, page in enumerate(pages, 1):
            start = page.casefold().find(query)
            if start >= 0:
                matches.append({"instrument": DOCUMENTS[device], "document": device, "page": number,
                                "preview": page[max(0,start-48):start+len(query)+74]})
    return {"matches": matches}


@app.get("/manuals/{instrument}.pdf")
def manual(instrument: str):
    if instrument not in DOCUMENTS:
        raise HTTPException(404, "未收录该手册。")
    pdf = DATA / "manuals" / (instrument + ".pdf")
    if not pdf.is_file():
        raise HTTPException(404, "本地 PDF 缺失，请通过资料卡上的原文链接访问。")
    return FileResponse(pdf, media_type="application/pdf")


@app.post("/api/ask")
def ask(question: Question, user=Depends(auth.optional_user), db: Session = Depends(get_db)):
    if question.observations:
        question.allow_external = False
    if question.allow_external and not user and models.info()["external"]:
        raise HTTPException(401, "请登录后使用外部模型。")
    return diagnose(question, sources(db, user is not None))


@app.get("/examples/waveform.csv")
def waveform_example():
    return FileResponse(ROOT / "examples" / "waveform.csv", media_type="text/csv")


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html", headers={"Cache-Control": "no-cache"})


if (DATA / "evidence").is_dir():
    app.mount("/evidence", StaticFiles(directory=DATA / "evidence"))
app.mount("/static", StaticFiles(directory=ROOT / "static"))
