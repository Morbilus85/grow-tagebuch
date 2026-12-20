import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select

from . import __version__, notify, services
from .db import DATA_DIR, engine, init_db
from .logic import climate
from .models import Run, SensorMapping
from .routes import api
from .seed import ensure_extras, seed, sync_training

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("grow")

FRONTEND = Path(os.environ.get("GROW_FRONTEND_DIR", Path(__file__).resolve().parents[2] / "frontend" / "dist"))


def options() -> dict:
    p = DATA_DIR / "options.json"
    try:
        return json.loads(p.read_text()) if p.exists() else {}
    except json.JSONDecodeError:
        return {}


async def sample_job():
    with Session(engine) as s:
        setup_ids = {m.setup_id for m in s.exec(select(SensorMapping)).all()}
        for sid in setup_ids:
            try:
                smp = await climate.sample(s, sid)
            except Exception as e:  # Sensorfehler dürfen die App nicht stoppen
                log.warning("Klima-Aufzeichnung Setup %s fehlgeschlagen: %s", sid, e)
                smp = None
            if smp is not None and smp.light_level:
                for run in s.exec(select(Run).where(Run.setup_id == sid, Run.status == "aktiv")).all():
                    try:
                        services.sync_light_level(s, run, smp.light_level)
                    except Exception as e:
                        log.warning("Lichtstufe Durchgang %s nicht übernommen: %s", run.id, e)
            try:
                await notify.climate_check(s, sid, smp)
            except Exception as e:
                log.warning("Klima-Alarm Setup %s fehlgeschlagen: %s", sid, e)


async def tasks_notify_job():
    with Session(engine) as s:
        try:
            if await notify.tasks_job(s):
                log.info("Aufgaben-Push gesendet")
        except Exception as e:
            log.warning("Aufgaben-Push fehlgeschlagen: %s", e)


def aggregate_job():
    with Session(engine) as s:
        n = climate.aggregate_old(s)
        if n:
            log.info("Klima: %s Stundenwerte verdichtet", n)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with Session(engine) as s:
        if seed(s):
            log.info("Startdaten angelegt")
        sync_training(s)
        from .logic import reservoir
        if reservoir.ensure_products(s):
            log.info("CANNA-Aqua-Produkte ergänzt")
        if ensure_extras(s):
            log.info("Zusatzprodukte (BoostX) im Düngeschema ergänzt")
    sched = AsyncIOScheduler()
    interval = int(options().get("climate_interval_minutes", 10) or 10)
    sched.add_job(sample_job, "interval", minutes=interval, id="climate", next_run_time=None)
    sched.add_job(aggregate_job, "cron", hour=3, minute=17, id="aggregate")
    sched.add_job(tasks_notify_job, "interval", minutes=5, id="tasks_notify")
    sched.start()
    sched.modify_job("climate", next_run_time=__import__("datetime").datetime.now())
    log.info("Grow-Tagebuch %s gestartet, Klima alle %s min", __version__, interval)
    yield
    sched.shutdown(wait=False)


app = FastAPI(title="Grow-Tagebuch", version=__version__, lifespan=lifespan)
app.include_router(api)


@app.get("/api/health")
def health():
    return {"ok": True, "version": __version__}


if (FRONTEND / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")


@app.get("/{path:path}")
def spa(path: str):
    f = FRONTEND / path
    if path and f.is_file():
        return FileResponse(f)
    index = FRONTEND / "index.html"
    if index.exists():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return {"msg": "Frontend nicht gebaut"}
