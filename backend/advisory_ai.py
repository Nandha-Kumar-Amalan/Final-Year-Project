from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from animal_profiles import load_animal_registry

ANIMAL_REGISTRY = load_animal_registry(PROJECT_ROOT)


def _risk_level(animal: str) -> str | None:
    return ANIMAL_REGISTRY.risk_by_name.get(str(animal or "").strip().lower())


def _time_context(ts: Any) -> tuple[str, str]:
    try:
        dt = datetime.fromisoformat(str(ts))
    except Exception:
        dt = datetime.now().astimezone()
    h = dt.hour
    phase = "night" if h < 6 or h >= 18 else "day"
    return dt.isoformat(), phase


def _severity(animal: str, confidence: float, distance_m: float | None) -> str:
    a = animal.lower().strip()
    base = 1
    risk = _risk_level(a)
    if risk == "high":
        base = 3
    elif risk == "medium":
        base = 2

    if confidence >= 0.85:
        base += 1
    if distance_m is not None and distance_m <= 25:
        base += 1

    if risk == "low":
        base = min(base, 2)

    if base >= 5:
        return "CRITICAL"
    if base == 4:
        return "HIGH"
    if base == 3:
        return "MEDIUM"
    return "LOW"


def _unavailable(reason: str) -> dict[str, Any]:
    return {
        "message": f"AI advisory unavailable ({reason}). Using safe fallback advisory.",
        "safety_measures": [],
    }


def _fallback_advisory(animal: str, severity: str) -> dict[str, Any]:
    a = animal.lower().strip()
    risk = _risk_level(a)
    if risk == "low":
        return {
            "message": f"{a.upper()} observed near camera area. Monitor calmly and avoid crowding.",
            "safety_measures": [
                "Maintain normal movement and avoid sudden approach.",
                "Keep children supervised and away from the immediate spot.",
                "Inform ranger desk only if behavior changes or crowds form.",
            ],
        }
    if risk == "medium":
        return {
            "message": f"{severity} alert: {a} detected near field boundary.",
            "safety_measures": [
                "Keep a safe distance and stop approaching the animal path.",
                "Move nearby people to a safer side of the field.",
                "Notify ranger team with exact location and time.",
            ],
        }
    return {
        "message": f"{severity} alert: {a if a else 'wild animal'} detected near settlement boundary.",
        "safety_measures": [
            "Move people indoors or to a secure shelter immediately.",
            "Do not provoke, chase, or block the animal movement route.",
            "Contact ranger control and wait for official clearance.",
        ],
    }


def _reason_from_exception(exc: Exception) -> str:
    txt = str(exc).replace("\n", " ").strip()
    if len(txt) > 160:
        txt = txt[:160] + "..."
    return txt or exc.__class__.__name__


def _ollama_error_reason(exc: Exception) -> str:
    try:
        import requests  # type: ignore

        if isinstance(exc, requests.HTTPError) and exc.response is not None:
            try:
                payload = exc.response.json()
                err = str(payload.get("error", "")).strip()
                if err:
                    return f"Ollama error: {err}"
            except Exception:
                pass
    except Exception:
        pass
    return _reason_from_exception(exc)


def _extract_json(text: str) -> dict[str, Any] | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            obj = json.loads(text[start : end + 1])
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None
    return None


def _env_int(name: str, default: int) -> int:
    try:
        v = int((os.getenv(name, str(default)) or str(default)).strip())
        return v if v > 0 else default
    except Exception:
        return default


def _ollama_first_available_model(base_url: str) -> str | None:
    try:
        import requests

        r = requests.get(f"{base_url}/api/tags", timeout=10)
        r.raise_for_status()
        data = r.json() or {}
        models = data.get("models", []) or []
        for m in models:
            name = str(m.get("name", "")).strip()
            if name:
                return name
    except Exception:
        return None
    return None


def _call_llm_json(provider: str, model: str, system_prompt: str, user_prompt: str) -> tuple[dict[str, Any] | None, str]:
    if provider == "ollama":
        import requests

        base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
        timeout = min(_env_int("OLLAMA_TIMEOUT_SEC", 120), 60)
        max_tokens = _env_int("OLLAMA_MAX_TOKENS", 220)

        prompt = f"{system_prompt}\n{user_prompt}\n"
        resp = requests.post(
            f"{base_url}/api/generate",
            json={
                "model": model,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.35, "num_predict": max_tokens},
            },
            timeout=timeout,
        )
        if resp.status_code >= 400:
            txt = ""
            try:
                txt = str((resp.json() or {}).get("error", "")).lower()
            except Exception:
                txt = resp.text.lower()
            if "model" in txt and "not found" in txt:
                fallback_model = _ollama_first_available_model(base_url)
                if fallback_model:
                    resp = requests.post(
                        f"{base_url}/api/generate",
                        json={
                            "model": fallback_model,
                            "prompt": prompt,
                            "stream": False,
                            "format": "json",
                            "options": {"temperature": 0.35, "num_predict": max_tokens},
                        },
                        timeout=timeout,
                    )
        resp.raise_for_status()
        raw = str((resp.json() or {}).get("response", "") or "")
        return _extract_json(raw), raw

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return None, ""

    from openai import OpenAI  # type: ignore

    client = OpenAI(api_key=api_key)
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    if hasattr(client, "responses"):
        rr = client.responses.create(
            model=model,
            temperature=0.35,
            max_output_tokens=320,
            input=messages,
        )
        raw = rr.output_text or ""
    else:
        cc = client.chat.completions.create(
            model=model,
            temperature=0.35,
            max_tokens=320,
            messages=messages,
        )
        raw = cc.choices[0].message.content or ""
    return _extract_json(raw), raw


def _risk_profile(animal: str) -> str:
    a = animal.lower().strip()
    risk = _risk_level(a)
    if risk == "high":
        return "high-risk wild animal"
    if risk == "medium":
        return "moderate-risk wild animal"
    if risk == "low":
        return "non-wild or low-risk animal/person"
    return "unknown-risk animal/person"


def generate_advisory(event: dict[str, Any]) -> dict[str, Any]:
    animal = str(event.get("animal", "unknown")).lower()
    conf = float(event.get("confidence", 0.0) or 0.0)
    distance_m = event.get("distance_m")
    distance_val = float(distance_m) if distance_m is not None else None
    ts_local, phase = _time_context(event.get("ts"))
    severity = _severity(animal, conf, distance_val)

    provider = os.getenv("ADVISORY_PROVIDER", "openai").strip().lower() or "openai"
    model = os.getenv("ADVISORY_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"

    context = {
        "animal": animal,
        "risk_profile": _risk_profile(animal),
        "severity": severity,
        "confidence": conf,
        "animal_lat": event.get("lat"),
        "animal_lon": event.get("lon"),
        "camera_lat": event.get("camera_lat"),
        "camera_lon": event.get("camera_lon"),
        "distance_m": distance_val,
        "bearing_deg": event.get("bearing_deg"),
        "device_id": event.get("device_id"),
        "detected_local_time": ts_local,
        "time_phase": phase,
    }

    system_prompt = (
        "You are a village safety monitoring assistant for animal/person intrusion detection. "
        "Generate context-aware alerts that vary by animal type, location, time-of-day, and severity. "
        "If risk_profile is non-wild or low-risk animal/person (example: human, cattle, deer, zebra), "
        "DO NOT use emergency language such as evacuate/dangerous/predator/critical. "
        "Use calm informational wording for those cases. "
        "Use emergency wording only for high-risk wild animals. "
        "Return STRICT JSON with keys: message, safety_measures. "
        "safety_measures must have exactly 3 items. "
        "No markdown, no extra keys, no preamble."
    )

    try:
        parsed, _ = _call_llm_json(
            provider,
            model,
            system_prompt,
            f"Detection context JSON: {json.dumps(context, ensure_ascii=True)}",
        )
        if not isinstance(parsed, dict):
            fb = _fallback_advisory(animal, severity)
            return {"message": fb["message"], "safety_measures": fb["safety_measures"]}

        msg = str(parsed.get("message", "")).strip()
        steps = parsed.get("safety_measures", [])

        if not msg:
            fb = _fallback_advisory(animal, severity)
            return {"message": fb["message"], "safety_measures": fb["safety_measures"]}
        if not isinstance(steps, list):
            fb = _fallback_advisory(animal, severity)
            return {"message": fb["message"], "safety_measures": fb["safety_measures"]}

        steps = [str(s).strip() for s in steps if str(s).strip()][:3]
        if len(steps) < 3:
            fb = _fallback_advisory(animal, severity)
            return {"message": msg or fb["message"], "safety_measures": fb["safety_measures"]}

        if animal and animal not in msg.lower():
            msg = f"{animal.upper()} {severity} alert: {msg}"

        return {"message": msg, "safety_measures": steps}
    except Exception as e:
        fb = _fallback_advisory(animal, severity)
        if provider == "ollama":
            reason = _ollama_error_reason(e)
        else:
            reason = _reason_from_exception(e)
        print(f"[ADVISORY] fallback used: {reason}")
        return {"message": fb["message"], "safety_measures": fb["safety_measures"]}
