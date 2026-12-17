import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.responses import FileResponse

from .config import ROOT, get_settings
from .db import init_db
from .routers import assets, conversations, decks, files, fonts, messages, showcase, skills, templates
from .services.assets import resolve_src


def setup_logging() -> None:
    """INFO logs of our own modules (app.*) to stderr next to uvicorn's, e.g. one line per DeepSeek call."""
    log = logging.getLogger("app")
    if not log.handlers:
        h = logging.StreamHandler()
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        log.addHandler(h)
        log.setLevel(logging.INFO)
        log.propagate = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    from .db import SessionLocal
    from .services.fonts import sync_fonts
    from .services import skills
    from .services.templates import sync_builtin
    db = SessionLocal()
    try:
        sync_fonts(db)
        sync_builtin(db)
        skills.sync_builtin(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    setup_logging()
    app = FastAPI(title="ppt-agent", version="0.3.2", lifespan=lifespan)

    @app.get("/api/health")
    def health():
        s = get_settings()
        return {"status": "ok", "version": "0.3.2", "openai_configured": bool(s.openai_api_key),
                "deepseek_configured": bool(s.deepseek_api_key)}

    app.include_router(conversations.router)
    app.include_router(files.router)
    app.include_router(messages.router)
    app.include_router(decks.router)
    app.include_router(templates.router)
    app.include_router(skills.router)
    app.include_router(showcase.router)
    app.include_router(fonts.router)
    app.include_router(assets.router)

    @app.get("/assets/{path:path}")
    def asset_file(path: str):
        p = resolve_src("/assets/" + path)
        if p is None or not p.is_file():
            raise HTTPException(404)
        return FileResponse(p, headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/icons/{name}.png")
    def icon_file(name: str, color: str = "000000"):
        from .services.icons import tinted_icon
        p = tinted_icon(name, color)
        if p is None:
            raise HTTPException(404)
        return FileResponse(p, media_type="image/png", headers={"Cache-Control": "public, max-age=604800"})

    @app.get("/fonts/{name}")
    def font_file(name: str):
        d = get_settings().fonts_path.resolve()
        p = (d / name).resolve()
        if not p.is_relative_to(d) or not p.is_file():
            raise HTTPException(404)
        return FileResponse(p, headers={"Cache-Control": "public, max-age=604800"})
    dist = ROOT / "web" / "dist"
    if (dist / "index.html").exists():
        # production: serve the built SPA (vite assetsDir = "static" so it doesn't clash with /assets)
        from fastapi.staticfiles import StaticFiles
        app.mount("/static", StaticFiles(directory=dist / "static"), name="static")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            f = (dist / path).resolve()
            if path and f.is_file() and f.is_relative_to(dist.resolve()):
                return FileResponse(f)
            if path.startswith(("api/", "assets/", "fonts/", "icons/")):
                raise HTTPException(404)
            return FileResponse(dist / "index.html")
    return app


app = create_app()
