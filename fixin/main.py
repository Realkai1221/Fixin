"""Fixin API, served on loopback by default."""
from contextlib import asynccontextmanager
import hashlib
import os

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import (__version__, attachments, auth, curator, dictation, documents, extraction,
               feedback, intake, models, research, trust, workflow)
from .db import Base, ROOT, engine, get_db
from .diagnose import Question, diagnose
from .instruments import custom_models
from .library import (DATA, DOCUMENTS, TicketSearch, has_manual, load_json,
                      load_sources, sources, statistics, ticket_references)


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
for module in (auth, workflow, attachments, extraction, intake, dictation, research, curator, feedback, documents):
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
        # Only manual uploads need space beyond the existing intake limit.
        upload = request.method == "POST" and request.url.path == "/api/documents"
        limit = (26 if upload else 6) * 1024 * 1024
        length = request.headers.get("content-length", "")
        if (len(request.headers.getlist("content-length")) != 1 or not length.isascii()
                or not length.isdigit() or len(length) > 10 or int(length) > limit):
            return JSONResponse({"detail": "请检查请求大小。"}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "microphone=(self)"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    if request.url.path.startswith("/api/"):
        private = "private" in response.headers.get("Cache-Control", "")
        response.headers["Cache-Control"] = "private, no-store" if private else "no-store"
    elif request.url.path.startswith(("/static/", "/ui/")):
        response.headers.setdefault("Cache-Control", "no-cache")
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
    visible = sources(db, user is not None)
    return {"name": "Fixin", "version": __version__, "llm": models.info(), "counts": statistics(visible),
            "custom_models": custom_models(visible),
            "pages": {key: len(pages) for key, pages in manual_text.items() if pages and has_manual(key)}}


@app.get("/api/library")
def library(user=Depends(auth.optional_user), db: Session = Depends(get_db)):
    return {"records": [trust.decorate(row) for row in sources(db, user is not None)]}


@app.post("/api/tickets/{ticket_id}/references")
def references(ticket_id: str, query: TicketSearch, user=Depends(auth.engineer_required),
               db: Session = Depends(get_db)):
    ticket = workflow._get_ticket(db, user, ticket_id)
    if ticket.status not in {"open", "draft"}:
        raise HTTPException(409, "工单已结案，请刷新工单。")
    return ticket_references(db, ticket, query)


class ManualQuery(BaseModel):
    q: str = Field(min_length=2, max_length=100)
    instrument: str = Field(default="", max_length=30)


@app.post("/api/manuals/search")
def search_manuals(query: ManualQuery):
    # Use the body for searches from the site to avoid logging user terms in access URLs.
    return search_pages(query.q, query.instrument)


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
    if question.observations or question.instrument == "custom":
        question.allow_external = False
    if question.allow_external and not user and models.info()["external"]:
        raise HTTPException(401, "请登录后使用外部模型。")
    result = diagnose(question, sources(db, user is not None))
    result["sources"] = [trust.decorate(row) for row in result["sources"]]
    result["leads"] = [trust.decorate(row) for row in result.get("leads", [])]
    result["feedback_token"] = feedback.issue_token(question, result, user)
    return result


@app.get("/examples/waveform.csv")
def waveform_example():
    return FileResponse(ROOT / "examples" / "waveform.csv", media_type="text/csv")


@app.get("/examples/training-manual.md")
def training_manual():
    return FileResponse(ROOT / "examples" / "training-manual.md", media_type="text/plain",
                        filename="training-manual.md")


def ui_prefix(directory):
    # Version the entire import graph, including relative ES modules and CSS imports.
    # A query on the HTML document alone leaves previously cached modules intact.
    digest = hashlib.sha256()
    for path in sorted(directory.iterdir()):
        if path.is_file() and (path.name == "index.html" or path.suffix in {".js", ".css", ".svg"}):
            digest.update(path.name.encode())
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return "/ui/" + digest.hexdigest()[:16]


STATIC = ROOT / "static"
UI_PATH = ui_prefix(STATIC)
INDEX = (STATIC / "index.html").read_text(encoding="utf-8").replace("/static/", UI_PATH + "/")


@app.get("/")
@app.get("/engineer")
@app.get("/static/index.html")
def index():
    return HTMLResponse(INDEX, headers={"Cache-Control": "no-store"})


if (DATA / "evidence").is_dir():
    app.mount("/evidence", StaticFiles(directory=DATA / "evidence"))
app.mount(UI_PATH, StaticFiles(directory=STATIC), name="ui")
app.mount("/static", StaticFiles(directory=STATIC))
