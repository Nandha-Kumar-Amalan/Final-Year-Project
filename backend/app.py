from __future__ import annotations

import os
import sys
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from advisory_ai import generate_advisory
from alerts import (
    configured_recipients,
    recipient_validation,
    send_online_alert,
    send_sms_bulk_alert,
    twilio_ready,
)
from config import settings
from models import DetectionEvent, HealthResponse, IngestResponse, utc_now_iso
from storage import get_event, init_db, insert_event, list_events, summary, update_event_meta

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from animal_profiles import load_animal_registry

app = FastAPI(title=settings.app_name, version=settings.app_version)
ANIMAL_REGISTRY = load_animal_registry(PROJECT_ROOT)

origins = [o.strip() for o in settings.allow_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if origins else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = PROJECT_ROOT / "frontend"
LEGACY_UI_DIR = FRONTEND_DIR / "legacy_html"
FRONTEND_DIST_DIR = FRONTEND_DIR / "dist"

FRONTEND_ASSETS_DIR = FRONTEND_DIST_DIR / "assets"
FRONTEND_INDEX_FILE = FRONTEND_DIST_DIR / "index.html"

if FRONTEND_ASSETS_DIR.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_ASSETS_DIR), name="site-assets")
app.mount("/uploads", StaticFiles(directory=Path("uploads")), name="uploads")


@app.on_event("startup")
def startup() -> None:
    init_db()
    Path("uploads").mkdir(exist_ok=True)
    provider = (os.getenv("ADVISORY_PROVIDER", "openai") or "openai").strip().lower()
    model = (os.getenv("ADVISORY_MODEL", "gpt-4o-mini") or "gpt-4o-mini").strip()
    validation = recipient_validation()
    print("[STARTUP] ----------------------------------------")
    print(f"[STARTUP] advisory_provider={provider} advisory_model={model}")
    print(f"[STARTUP] twilio_ready={twilio_ready()} recipients={validation.get('recipient_count', 0)}")
    if validation.get("warnings"):
        print(f"[STARTUP] recipient_warnings={validation.get('warnings')}")
    print(f"[STARTUP] frontend_dist_ready={FRONTEND_INDEX_FILE.exists()}")
    print("[STARTUP] ----------------------------------------")


def _render_ui(name: str) -> str:
    return (LEGACY_UI_DIR / name).read_text(encoding="utf-8")


def _site_ready() -> bool:
    return FRONTEND_INDEX_FILE.exists()


def _render_site_or_fallback(fallback_file: str) -> str:
    if _site_ready():
        return FRONTEND_INDEX_FILE.read_text(encoding="utf-8")
    return _render_ui(fallback_file)


def _alert_level(animal: str) -> str:
    risk = ANIMAL_REGISTRY.risk_by_name.get(str(animal or "").strip().lower())
    if risk == "high":
        return "HIGH"
    if risk == "medium":
        return "MEDIUM"
    return "LOW"


def _truthy(val: str | None, default: bool = True) -> bool:
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _village_rows(limit: int = 30) -> list[dict]:
    rows = []
    for e in list_events(limit=limit):
        animal = (e.get("animal") or "").strip().lower()
        meta = e.get("meta") if isinstance(e.get("meta"), dict) else {}
        advisory = meta.get("ai_advisory") if isinstance(meta, dict) else None

        message = "AI advisory not yet available."
        measures: list[str] = []
        if isinstance(advisory, dict):
            message = str(advisory.get("message") or message)
            sm = advisory.get("safety_measures")
            if isinstance(sm, list):
                measures = [str(x) for x in sm][:3]

        sms_meta = meta.get("sms") if isinstance(meta, dict) else {}
        sms_meta = sms_meta if isinstance(sms_meta, dict) else {}

        history = sms_meta.get("history", [])
        history = history if isinstance(history, list) else []
        last_entry = history[-1] if history and isinstance(history[-1], dict) else {}
        rows.append(
            {
                "id": e.get("id"),
                "ts": e.get("ts"),
                "animal": animal or "unknown",
                "confidence": e.get("confidence"),
                "lat": e.get("lat"),
                "lon": e.get("lon"),
                "device_id": e.get("device_id"),
                "level": _alert_level(animal),
                "message": message,
                "safety_measures": measures,
                "image_url": (
                    (meta.get("image_url") if isinstance(meta, dict) else None)
                    or (os.getenv("ALERT_IMAGE_URL", "").strip() or None)
                ),
                "sms_pending": bool(sms_meta.get("pending", False)),
                "sms_approved": bool(sms_meta.get("approved", False)),
                "sms_sent_count": len(history),
                "sms_approved_at": sms_meta.get("approved_at"),
                "sms_approved_by": sms_meta.get("approved_by"),
                "sms_channel": sms_meta.get("channel"),
                "sms_last_sent_at": last_entry.get("sent_at"),
            }
        )
    return rows


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return _render_site_or_fallback("home.html")


@app.get("/ranger", response_class=HTMLResponse)
def ranger_ui() -> str:
    return _render_site_or_fallback("ranger.html")


@app.get("/login", response_class=HTMLResponse)
@app.get("/map", response_class=HTMLResponse)
@app.get("/history", response_class=HTMLResponse)
@app.get("/analytics", response_class=HTMLResponse)
def ranger_spa_routes() -> str:
    return _render_site_or_fallback("ranger.html")


@app.get("/village", response_class=HTMLResponse)
def village_ui() -> str:
    return _render_site_or_fallback("village.html")


@app.get("/vite.svg")
def vite_svg() -> FileResponse:
    icon = FRONTEND_DIST_DIR / "vite.svg"
    if icon.exists():
        return FileResponse(icon)
    raise HTTPException(status_code=404, detail="vite.svg not found")


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", service=settings.app_name, ts=utc_now_iso())


@app.post("/ingest", response_model=IngestResponse)
def ingest(event: DetectionEvent, background_tasks: BackgroundTasks) -> IngestResponse:
    row = {"ts": utc_now_iso(), **event.model_dump()}

    meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
    if row.get("camera_lat") is None or row.get("camera_lon") is None:
        meta["location_warning"] = "camera_location_missing"
    if row.get("image_path"):
        meta["image_url"] = str(row.get("image_path"))
    meta["ai_advisory"] = {
        "message": "AI advisory pending.",
        "safety_measures": [],
    }
    meta["sms"] = {
        "pending": True,
        "approved": False,
        "approved_at": None,
        "approved_by": None,
        "sent_to": [],
        "failed_to": [],
        "sent_at": None,
        "history": [],
    }
    row["meta"] = meta

    event_id = insert_event(row)

    def _update_advisory(ev_id: int, ev_row: dict) -> None:
        advisory = generate_advisory(ev_row)
        ev = get_event(ev_id)
        if not ev:
            return
        ev_meta = ev.get("meta") if isinstance(ev.get("meta"), dict) else {}
        ev_meta["ai_advisory"] = advisory
        update_event_meta(ev_id, ev_meta)

    background_tasks.add_task(_update_advisory, event_id, row)
    send_online_alert({"id": event_id, "sms": "pending_approval", **row})
    return IngestResponse(ok=True, event_id=event_id)


@app.post("/upload-image")
async def upload_image(file: UploadFile = File(...)) -> dict:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")
    suffix = Path(file.filename).suffix or ".jpg"
    if suffix.lower() not in {".jpg", ".jpeg", ".png"}:
        suffix = ".jpg"
    ts = utc_now_iso().replace(":", "-")
    name = f"snapshot_{ts}{suffix}"
    out_path = Path("uploads") / name
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    out_path.write_bytes(data)
    return {"ok": True, "url": f"/uploads/{name}"}


@app.get("/events")
def events(limit: int = 100) -> dict:
    limit = max(1, min(limit, 1000))
    return {"events": list_events(limit=limit)}


@app.get("/stats")
def stats() -> dict:
    return summary()


@app.get("/village-feed")
def village_feed(limit: int = 20) -> dict:
    limit = max(1, min(limit, 100))
    return {"alerts": _village_rows(limit=limit)}


@app.get("/sms/recipients")
def sms_recipients() -> dict:
    nums = configured_recipients()
    return {"twilio_ready": twilio_ready(), "count": len(nums), "recipients": nums}


@app.get("/config/validation")
def config_validation() -> dict:
    validation = recipient_validation()
    return {
        "twilio_ready": twilio_ready(),
        "recipient_count": validation.get("recipient_count", 0),
        "invalid_recipients": validation.get("invalid_recipients", []),
        "warnings": validation.get("warnings", []),
    }


@app.post("/alerts/{event_id}/approve-sms")
def approve_sms_alert(event_id: int, approver: str = "ranger") -> dict:
    ev = get_event(event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found")

    meta = ev.get("meta") if isinstance(ev.get("meta"), dict) else {}
    sms = meta.get("sms") if isinstance(meta.get("sms"), dict) else {}
    history = sms.get("history")
    history = history if isinstance(history, list) else []

    advisory = meta.get("ai_advisory") if isinstance(meta.get("ai_advisory"), dict) else {}
    alert_text = str(advisory.get("message") or "").strip()
    safety = advisory.get("safety_measures", [])
    if not isinstance(safety, list):
        safety = []
    safety = [str(x).strip() for x in safety if str(x).strip()][:3]
    animal = str(ev.get("animal") or "unknown").strip()
    cam_lat = ev.get("camera_lat")
    cam_lon = ev.get("camera_lon")
    loc_lat = cam_lat if cam_lat is not None else ev.get("lat")
    loc_lon = cam_lon if cam_lon is not None else ev.get("lon")
    loc_text = f"{loc_lat}, {loc_lon}" if loc_lat is not None and loc_lon is not None else "unknown"
    event_ts = ev.get("ts") or ""
    risk_level = _alert_level(animal)

    if not alert_text:
        alert_text = (
            f"Wildlife alert: {animal} near {loc_text} at {event_ts}. "
            "Stay safe and follow ranger instructions."
        )

    recipients = configured_recipients()
    if not recipients:
        raise HTTPException(status_code=400, detail="No preconfigured recipient numbers found")

    channel = "twilio_sms"
    sent_at = utc_now_iso()
    base_url = (os.getenv("PUBLIC_BASE_URL", "") or os.getenv("FRONTEND_BASE_URL", "") or "http://127.0.0.1:8000").strip()
    map_link = ""
    if loc_lat is not None and loc_lon is not None:
        map_link = f"{base_url.rstrip('/')}/map?lat={loc_lat}&lon={loc_lon}"
    ranger_contact = os.getenv("RANGER_CONTACT", "+91 90000 00000").strip()

    lines = [
        "Wildlife Alert",
        f"Animal: {animal}",
        f"Location: {loc_text}",
        f"Time: {event_ts}",
        f"Risk Level: {risk_level}",
        f"AI advisory: {alert_text}",
        f"Forest Ranger Contact: {ranger_contact}",
    ]
    if map_link:
        lines.append(f"Live map: {map_link}")
    if safety:
        lines.append("Safety measures:")
        lines.extend([f"{i + 1}. {s}" for i, s in enumerate(safety)])

    image_url = ""
    if isinstance(meta, dict):
        image_url = str(meta.get("image_url") or "").strip()
    if not image_url:
        p = str(ev.get("image_path") or "").strip()
        image_url = p
    if not image_url:
        image_url = os.getenv("ALERT_IMAGE_URL", "").strip()
    if image_url and not image_url.startswith(("http://", "https://")):
        image_url = f"{base_url.rstrip('/')}/{image_url.lstrip('/')}"
    if image_url:
        lines.append(f"Image: {image_url}")

    lines.append(f"Ref: EVT-{event_id} @ {sent_at}")
    sms_text = "\n".join(lines)
    result = send_sms_bulk_alert(sms_text, recipients, media_url=image_url or None)
    history.append(
        {
            "sent_at": sent_at,
            "approved_by": approver,
            "channel": channel,
            "sent_to": result.get("sent_to", []),
            "failed_to": result.get("failed_to", []),
            "errors": result.get("errors", []),
        }
    )

    sms.update(
        {
            "pending": False,
            "approved": True,
            "approved_at": utc_now_iso(),
            "approved_by": approver,
            "channel": channel,
            "sent_to": result.get("sent_to", []),
            "failed_to": result.get("failed_to", []),
            "sent_at": sent_at,
            "history": history,
        }
    )
    meta["sms"] = sms
    update_event_meta(event_id, meta)

    return {
        "ok": True,
        "status": "sent",
        "channel": channel,
        "event_id": event_id,
        "sent_to": sms.get("sent_to", []),
        "failed_to": sms.get("failed_to", []),
        "errors": result.get("errors", []),
        "sent_at": sent_at,
        "sms_sent_count": len(history),
    }
