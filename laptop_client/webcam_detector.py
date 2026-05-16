from __future__ import annotations

import argparse
import math
import subprocess
import time
import shutil
from datetime import datetime, timezone
from pathlib import Path

import cv2
import requests


def normalize_label(label: str) -> str:
    return str(label).strip().lower().replace("-", "_").replace(" ", "_")


def display_label(label: str) -> str:
    return str(label).strip().replace("_", " ")


def load_project_classes(project_root: Path) -> list[str]:
    data_yaml = project_root / "ai" / "data.yaml"
    if not data_yaml.exists():
        return []

    classes: list[str] = []
    in_names = False
    for raw in data_yaml.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = raw.strip()
        if not in_names:
            if stripped == "names:":
                in_names = True
            continue

        if not stripped:
            continue
        if not raw.startswith((" ", "\t", "-")):
            break
        if raw.lstrip().startswith("-"):
            name = raw.lstrip()[1:].strip()
            if name:
                classes.append(name)
            continue
        if ":" in stripped:
            _, name = stripped.split(":", 1)
            name = name.strip()
            if name:
                classes.append(name)
            continue
        break

    return classes


def resolve_default_model(project_root: Path) -> Path:
    run_models = sorted(
        (project_root / "ai" / "runs").glob("*/weights/best.pt"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if run_models:
        return run_models[0]

    detect_run_models = sorted(
        (project_root / "ai" / "runs" / "detect").glob("**/weights/best.pt"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if detect_run_models:
        return detect_run_models[0]

    ai_model = project_root / "ai" / "yolov8n.pt"
    if ai_model.exists():
        return ai_model

    root_model = project_root / "yolov8n.pt"
    if root_model.exists():
        return root_model

    client_model = project_root / "laptop_client" / "yolov8n.pt"
    if client_model.exists():
        return client_model

    return ai_model


def build_allowed_class_ids(model_names: dict[int, str], project_classes: list[str]) -> list[int]:
    if not project_classes:
        return sorted(model_names)

    allowed_names = {normalize_label(name) for name in project_classes}
    allowed_ids: list[int] = []
    for class_id, class_name in sorted(model_names.items()):
        if normalize_label(class_name) in allowed_names:
            allowed_ids.append(class_id)

    return allowed_ids


def count_boxes(result) -> int:
    boxes = result.boxes
    return 0 if boxes is None else len(boxes)


def get_ip_location(timeout: float = 3.0) -> tuple[float | None, float | None]:
    providers = (
        "https://ipinfo.io/json",
        "https://ipapi.co/json/",
    )
    for url in providers:
        try:
            res = requests.get(url, timeout=timeout)
            data = res.json()
            if "loc" in data and data["loc"]:
                lat_s, lon_s = str(data["loc"]).split(",")
                return float(lat_s), float(lon_s)
            lat = data.get("latitude")
            lon = data.get("longitude")
            if lat is not None and lon is not None:
                return float(lat), float(lon)
        except Exception:
            continue
    return None, None


def get_windows_live_location(timeout_sec: int = 8) -> tuple[float | None, float | None]:
    # Uses Windows Location Service (Wi-Fi/cell/GNSS). Requires OS location permission enabled.
    ps_script = r"""
Add-Type -AssemblyName System.Device
$watcher = New-Object System.Device.Location.GeoCoordinateWatcher
$ok = $watcher.TryStart($false, [TimeSpan]::FromSeconds(%TIMEOUT%))
if (-not $ok) { Write-Output "ERR"; exit 0 }
$c = $watcher.Position.Location
if ($c -and -not $c.IsUnknown) {
  Write-Output ("{0},{1}" -f $c.Latitude, $c.Longitude)
} else {
  Write-Output "ERR"
}
"""
    script = ps_script.replace("%TIMEOUT%", str(max(2, int(timeout_sec))))
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", script],
            text=True,
            timeout=max(4, int(timeout_sec) + 2),
        ).strip()
        if not out or out.upper() == "ERR":
            return None, None
        lat_s, lon_s = out.split(",", 1)
        return float(lat_s), float(lon_s)
    except Exception:
        return None, None


def get_device_live_location(
    timeout_sec: int = 8,
    allow_ip_fallback: bool = False,
) -> tuple[float | None, float | None, str, str | None]:
    lat, lon = get_windows_live_location(timeout_sec=timeout_sec)
    if lat is not None and lon is not None:
        return lat, lon, "windows_live", None
    if allow_ip_fallback:
        ip_lat, ip_lon = get_ip_location(timeout=float(timeout_sec))
        if ip_lat is not None and ip_lon is not None:
            return ip_lat, ip_lon, "ip_fallback", "Approximate location from IP geolocation."
    return None, None, "unavailable", "Live location unavailable."


def apply_coord_offset(
    lat: float | None,
    lon: float | None,
    lat_offset: float,
    lon_offset: float,
) -> tuple[float | None, float | None]:
    if lat is None or lon is None:
        return None, None
    return lat + lat_offset, lon + lon_offset


def destination_point(lat: float, lon: float, distance_m: float, bearing_deg: float) -> tuple[float, float]:
    r = 6371000.0
    lat1 = math.radians(lat)
    lon1 = math.radians(lon)
    brng = math.radians(bearing_deg)
    ang_dist = distance_m / r

    lat2 = math.asin(
        math.sin(lat1) * math.cos(ang_dist)
        + math.cos(lat1) * math.sin(ang_dist) * math.cos(brng)
    )
    lon2 = lon1 + math.atan2(
        math.sin(brng) * math.sin(ang_dist) * math.cos(lat1),
        math.cos(ang_dist) - math.sin(lat1) * math.sin(lat2),
    )

    return math.degrees(lat2), math.degrees(lon2)


def estimate_distance_m(box_width_px: float, frame_width_px: int, hfov_deg: float, real_width_m: float) -> float | None:
    if box_width_px <= 0 or frame_width_px <= 0 or hfov_deg <= 0:
        return None
    focal_px = frame_width_px / (2.0 * math.tan(math.radians(hfov_deg / 2.0)))
    return (real_width_m * focal_px) / box_width_px


def apply_clahe_bgr(frame: cv2.typing.MatLike, clip_limit: float = 2.0, tile_grid: int = 8):
    # Improve local contrast in low-light scenes by equalizing luminance per tile.
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(tile_grid, tile_grid))
    l2 = clahe.apply(l)
    merged = cv2.merge((l2, a, b))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def apply_robust_retinex_bgr(frame: cv2.typing.MatLike, sigma: float = 80.0, gain: float = 128.0):
    """
    Robust Retinex-style normalization:
    - Estimates illumination via Gaussian smoothing.
    - Computes reflectance in log domain.
    - Re-normalizes to stable display range to reduce shadows/extreme lighting.
    """
    src = frame.astype("float32") + 1.0
    illumination = cv2.GaussianBlur(src, (0, 0), sigmaX=sigma, sigmaY=sigma)
    reflectance = cv2.log(src) - cv2.log(illumination + 1.0)
    reflectance = cv2.normalize(reflectance, None, 0, gain, cv2.NORM_MINMAX)
    return reflectance.clip(0, 255).astype("uint8")


def send_event(
    backend_url: str,
    animal: str,
    confidence: float,
    animal_lat: float | None,
    animal_lon: float | None,
    camera_lat: float | None,
    camera_lon: float | None,
    distance_m: float | None,
    bearing_deg: float | None,
    raw_label: str,
    device_id: str,
    location_source: str,
    location_refresh_ts: str,
    location_accuracy_note: str | None,
    image_url: str | None = None,
) -> None:
    payload = {
        "animal": animal,
        "confidence": float(confidence),
        "lat": animal_lat,
        "lon": animal_lon,
        "camera_lat": camera_lat,
        "camera_lon": camera_lon,
        "distance_m": distance_m,
        "bearing_deg": bearing_deg,
        "device_id": device_id,
        "image_path": image_url,
        "raw_label": raw_label,
        "meta": {
            "source": "laptop_client_v2",
            "location_source": location_source,
            "location_refresh_ts": location_refresh_ts,
            "location_accuracy_note": location_accuracy_note,
        },
    }
    try:
        r = requests.post(f"{backend_url.rstrip('/')}/ingest", json=payload, timeout=(5, 20))
        print(f"[{datetime.now(timezone.utc).isoformat()}] POST /ingest -> {r.status_code} {r.text}")
    except Exception as e:
        print(f"Failed to send event: {e}")


def append_log(log_file: str, line: str) -> None:
    path = Path(log_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def prompt_input_mode() -> str:
    while True:
        print("Select detection mode:")
        print("  a) Detect from photo")
        print("  b) Detect from video")
        print("  c) Detect in live from camera")
        print("  d) Detect from YouTube video link")
        choice = input("Enter a / b / c / d: ").strip().lower()
        if choice in {"a", "photo", "image", "img", "1"}:
            return "image"
        if choice in {"b", "video", "vid", "2"}:
            return "video"
        if choice in {"c", "live", "camera", "cam", "3"}:
            return "live"
        if choice in {"d", "youtube", "yt", "4"}:
            return "youtube"
        print("Invalid selection. Please choose a, b, c, or d.")


def prompt_path(label: str) -> Path:
    while True:
        raw = input(f"Enter {label} path: ").strip().strip('"').strip("'")
        if not raw:
            print("Path cannot be empty.")
            continue
        path = Path(raw).expanduser()
        if path.exists():
            return path
        print(f"File not found: {path}")


def prompt_text(label: str) -> str:
    while True:
        raw = input(f"Enter {label}: ").strip().strip('"').strip("'")
        if raw:
            return raw
        print(f"{label} cannot be empty.")


def resolve_youtube_stream(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return url
    if shutil.which("yt-dlp") is None:
        return url
    try:
        result = subprocess.check_output(
            ["yt-dlp", "-g", "-f", "best", url],
            text=True,
            timeout=20,
        )
        stream_url = (result.splitlines()[0] if result else "").strip()
        return stream_url or url
    except Exception:
        return url


def detect_on_frame(
    frame: cv2.typing.MatLike,
    model,
    allowed_class_ids: list[int],
    normalized_project_classes: set[str],
    args: argparse.Namespace,
    animal_width_m: dict[str, float],
    cam_lat: float | None,
    cam_lon: float | None,
    unknown_label_counts: dict[str, int],
) -> tuple[list[dict], str]:
    frame_h, frame_w = frame.shape[:2]
    enhanced_frame = frame
    if not args.disable_clahe:
        enhanced_frame = apply_clahe_bgr(
            frame,
            clip_limit=max(0.1, float(args.clahe_clip_limit)),
            tile_grid=max(2, int(args.clahe_tile_grid)),
        )
    if args.enable_retinex:
        enhanced_frame = apply_robust_retinex_bgr(
            enhanced_frame,
            sigma=max(1.0, float(args.retinex_sigma)),
            gain=max(1.0, float(args.retinex_gain)),
        )

    predict_kwargs = {
        "conf": args.conf,
        "imgsz": args.imgsz,
        "classes": allowed_class_ids or None,
        "verbose": False,
    }
    result = model.predict(frame, **predict_kwargs)[0]
    inference_source = "raw"
    if count_boxes(result) == 0 and (not args.disable_clahe or args.enable_retinex):
        enhanced_result = model.predict(enhanced_frame, **predict_kwargs)[0]
        if count_boxes(enhanced_result) > 0:
            result = enhanced_result
            inference_source = "enhanced"

    detections: list[dict] = []
    if result.boxes is not None and len(result.boxes) > 0:
        for box in result.boxes:
            cls_id = int(box.cls[0].item())
            conf = float(box.conf[0].item())
            name = str(result.names[cls_id]).strip()
            normalized_name = normalize_label(name)
            if normalized_project_classes and normalized_name not in normalized_project_classes:
                unknown_label_counts[name] = unknown_label_counts.get(name, 0) + 1
                continue

            x1, y1, x2, y2 = box.xyxy[0].tolist()
            box_w = max(1.0, float(x2 - x1))
            center_x = float((x1 + x2) / 2.0)
            real_width = animal_width_m.get(normalized_name, 1.0)
            distance_m = estimate_distance_m(box_w, frame_w, args.camera_hfov_deg, real_width)
            relative_deg = ((center_x - (frame_w / 2.0)) / (frame_w / 2.0)) * (args.camera_hfov_deg / 2.0)
            bearing_deg = (args.camera_bearing_deg + relative_deg) % 360.0

            animal_lat = None
            animal_lon = None
            if distance_m is not None and cam_lat is not None and cam_lon is not None:
                animal_lat, animal_lon = destination_point(cam_lat, cam_lon, distance_m, bearing_deg)

            detections.append(
                {
                    "animal": name,
                    "raw_label": name,
                    "conf": conf,
                    "x1": int(x1),
                    "y1": int(y1),
                    "x2": int(x2),
                    "y2": int(y2),
                    "distance_m": distance_m,
                    "bearing_deg": bearing_deg,
                    "animal_lat": animal_lat,
                    "animal_lon": animal_lon,
                }
            )

    detections.sort(key=lambda d: d["conf"], reverse=True)
    detections = detections[: max(1, args.max_detections)]
    return detections, inference_source


def resize_to_fit(frame: cv2.typing.MatLike, max_w: int, max_h: int):
    h, w = frame.shape[:2]
    if max_w <= 0 or max_h <= 0:
        return frame
    scale = min(max_w / float(w), max_h / float(h))
    if scale >= 1.0:
        return frame
    new_w = max(1, int(w * scale))
    new_h = max(1, int(h * scale))
    return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)


def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
    trained_default = resolve_default_model(project_root)
    model_default = str(trained_default)

    parser = argparse.ArgumentParser(description="Laptop webcam animal detector with geo-estimation")
    parser.add_argument("--backend-url", default="http://127.0.0.1:8000")
    parser.add_argument("--device-id", default="laptop-cam-01")
    parser.add_argument("--camera-index", type=int, default=0)
    parser.add_argument("--model", default=model_default)
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--cooldown", type=float, default=8.0, help="Seconds between alerts")
    parser.add_argument(
        "--location-mode",
        choices=["live"],
        default="live",
        help="Always use live device location as camera location.",
    )
    parser.add_argument("--loc-refresh-sec", type=float, default=10.0)
    parser.add_argument(
        "--loc-timeout-sec",
        type=int,
        default=8,
        help="Timeout for live location query.",
    )
    parser.add_argument(
        "--allow-ip-fallback",
        action="store_true",
        help="Allow approximate IP-based location if Windows live location is unavailable.",
    )
    parser.add_argument(
        "--lat-offset",
        type=float,
        default=0.0,
        help="Manual correction added to live location latitude (degrees).",
    )
    parser.add_argument(
        "--lon-offset",
        type=float,
        default=0.0,
        help="Manual correction added to live location longitude (degrees).",
    )
    parser.add_argument(
        "--true-lat",
        type=float,
        default=None,
        help="Known true camera latitude for one-time startup calibration.",
    )
    parser.add_argument(
        "--true-lon",
        type=float,
        default=None,
        help="Known true camera longitude for one-time startup calibration.",
    )
    parser.add_argument("--camera-bearing-deg", type=float, default=0.0, help="0=N,90=E")
    parser.add_argument("--camera-hfov-deg", type=float, default=70.0)
    parser.add_argument("--max-detections", type=int, default=20, help="Max detections to process per frame")
    parser.add_argument("--log-file", default="logs/detections.txt")
    parser.add_argument("--disable-clahe", action="store_true", help="Disable CLAHE preprocessing before detection.")
    parser.add_argument("--clahe-clip-limit", type=float, default=2.0, help="CLAHE clip limit (default: 2.0).")
    parser.add_argument("--clahe-tile-grid", type=int, default=8, help="CLAHE tile grid size (default: 8).")
    parser.add_argument(
        "--enable-retinex",
        action="store_true",
        help="Enable Robust Retinex preprocessing to normalize illumination and suppress shadows.",
    )
    parser.add_argument("--retinex-sigma", type=float, default=80.0, help="Retinex illumination blur sigma (default: 80).")
    parser.add_argument("--retinex-gain", type=float, default=128.0, help="Retinex normalization gain (default: 128).")
    parser.add_argument("--imgsz", type=int, default=640, help="Inference image size.")
    parser.add_argument(
        "--input-mode",
        choices=["image", "video", "live", "youtube"],
        default=None,
        help="Detection source: image, video, live camera, or youtube. If omitted, you will be prompted.",
    )
    parser.add_argument("--image-path", default=None, help="Image path for image mode.")
    parser.add_argument("--video-path", default=None, help="Video path for video mode.")
    parser.add_argument("--youtube-url", default=None, help="YouTube video URL for youtube mode.")
    parser.add_argument("--display-width", type=int, default=1280, help="Max display width for preview window.")
    parser.add_argument("--display-height", type=int, default=720, help="Max display height for preview window.")
    parser.add_argument("--no-snapshot", action="store_true", help="Disable snapshot upload on alerts.")
    parser.add_argument("--snapshot-dir", default="logs/snapshots", help="Local folder to save snapshots.")
    args = parser.parse_args()

    from ultralytics import YOLO  # type: ignore

    project_classes = load_project_classes(project_root)
    normalized_project_classes = {normalize_label(label) for label in project_classes}
    animal_width_m = {
        "rhino": 2.0,
        "badger": 0.5,
        "bison": 2.0,
        "black_bear": 1.4,
        "brown_bear": 1.6,
        "cats": 0.35,
        "cow": 1.8,
        "crocodile": 0.8,
        "deer": 0.8,
        "dog": 0.5,
        "elephant": 3.0,
        "fox": 0.45,
        "gorilla": 0.8,
        "hippopotamus": 1.5,
        "humans": 0.5,
        "hyena": 0.7,
        "jaguar": 0.9,
        "kangaroo": 0.7,
        "wild_boar": 1.2,
        "leopard": 0.9,
        "lion": 1.0,
        "moose": 1.7,
        "nilgai": 1.2,
        "panther": 0.9,
        "polar_bear": 1.6,
        "porcuine": 0.4,
        "puma": 0.9,
        "python": 0.15,
        "tiger": 1.8,
        "wolf": 0.8,
    }

    cam_lat, cam_lon = None, None
    last_loc_refresh = -1e9
    last_loc_ok = "never"
    last_location_source = "unavailable"
    last_location_note: str | None = None
    last_location_refresh_ts = datetime.now(timezone.utc).isoformat()
    lat_offset = float(args.lat_offset)
    lon_offset = float(args.lon_offset)
    unknown_label_counts: dict[str, int] = {}

    raw_lat, raw_lon, loc_source, loc_note = get_device_live_location(
        timeout_sec=args.loc_timeout_sec,
        allow_ip_fallback=args.allow_ip_fallback,
    )
    if (
        raw_lat is not None
        and raw_lon is not None
        and args.true_lat is not None
        and args.true_lon is not None
    ):
        # Optional calibration to compensate any remaining location bias.
        lat_offset = float(args.true_lat) - raw_lat
        lon_offset = float(args.true_lon) - raw_lon

    live_lat, live_lon = apply_coord_offset(raw_lat, raw_lon, lat_offset, lon_offset)
    if live_lat is not None and live_lon is not None:
        cam_lat, cam_lon = live_lat, live_lon
        last_loc_ok = datetime.now().strftime("%H:%M:%S")
        last_location_source = loc_source
        last_location_note = loc_note
        last_location_refresh_ts = datetime.now(timezone.utc).isoformat()
    else:
        last_location_source = loc_source
        last_location_note = loc_note
        print(
            "Warning: live device location is unavailable. "
            "Animal detection will continue without coordinates."
        )
        print(
            "Enable Windows Location access or use --allow-ip-fallback "
            "if approximate coordinates are acceptable."
        )

    print(f"Initial camera location lat={cam_lat}, lon={cam_lon}")
    print(f"Location mode={args.location_mode}, refresh every {args.loc_refresh_sec}s")
    print(f"CLAHE preprocessing={'OFF' if args.disable_clahe else 'ON'}")
    print(f"Retinex preprocessing={'ON' if args.enable_retinex else 'OFF'}")
    print(f"Location correction offsets lat={lat_offset:+.6f}, lon={lon_offset:+.6f}")
    print(f"Initial location source={last_location_source}")
    print(f"Camera bearing={args.camera_bearing_deg} deg, HFOV={args.camera_hfov_deg} deg")
    print(f"Using model: {Path(args.model).expanduser().resolve()}")
    if project_classes:
        print(f"Project classes loaded from ai/data.yaml: {[display_label(name) for name in project_classes]}")
    print(f"Logging detections to: {args.log_file}")
    print("Press 'q' to quit")

    model = YOLO(args.model)
    allowed_class_ids = build_allowed_class_ids(model.names, project_classes)
    allowed_class_names = [display_label(model.names[class_id]) for class_id in allowed_class_ids]
    if project_classes and not allowed_class_ids:
        raise RuntimeError(
            "The trained model classes do not match ai/data.yaml. "
            "Train/export the model with this dataset or pass the correct --model path."
        )
    if allowed_class_names:
        print(f"Detecting animal classes from trained model: {allowed_class_names}")

    input_mode = args.input_mode or prompt_input_mode()

    def refresh_location(now_ts: float) -> None:
        nonlocal cam_lat, cam_lon, last_loc_refresh, last_loc_ok, last_location_source, last_location_note, last_location_refresh_ts
        if now_ts - last_loc_refresh >= args.loc_refresh_sec:
            raw_lat, raw_lon, loc_source, loc_note = get_device_live_location(
                timeout_sec=args.loc_timeout_sec,
                allow_ip_fallback=args.allow_ip_fallback,
            )
            live_lat, live_lon = apply_coord_offset(raw_lat, raw_lon, lat_offset, lon_offset)
            if live_lat is not None and live_lon is not None:
                cam_lat, cam_lon = live_lat, live_lon
                last_loc_ok = datetime.now().strftime("%H:%M:%S")
                last_location_source = loc_source
                last_location_note = loc_note
                last_location_refresh_ts = datetime.now(timezone.utc).isoformat()
            last_loc_refresh = now_ts

    def render_overlay(frame, detections, inference_source) -> None:
        frame_h, frame_w = frame.shape[:2]
        if detections:
            cv2.putText(
                frame,
                f"Detected targets: {len(detections)} ({inference_source})",
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.75,
                (0, 255, 0),
                2,
                cv2.LINE_AA,
            )
            for det in detections:
                cv2.rectangle(frame, (det["x1"], det["y1"]), (det["x2"], det["y2"]), (0, 255, 0), 2)
                label = f'{display_label(det["animal"])} {det["conf"]:.2f}'
                cv2.putText(
                    frame,
                    label,
                    (det["x1"], max(20, det["y1"] - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 255),
                    2,
                    cv2.LINE_AA,
                )
        else:
            cv2.putText(
                frame,
                f"No target animal ({inference_source})",
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 0, 255),
                2,
                cv2.LINE_AA,
            )

        cv2.putText(frame, f"camera_lat={cam_lat}, camera_lon={cam_lon}", (20, frame_h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 0), 2, cv2.LINE_AA)
        cv2.putText(
            frame,
            f"loc_mode={args.location_mode} source={last_location_source} last_live_fix={last_loc_ok} off=({lat_offset:+.5f},{lon_offset:+.5f})",
            (20, frame_h - 50),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (200, 255, 200),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            f"CLAHE={'OFF' if args.disable_clahe else 'ON'} clip={args.clahe_clip_limit:.1f} tile={args.clahe_tile_grid}",
            (20, frame_h - 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (180, 220, 255),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            f"Retinex={'ON' if args.enable_retinex else 'OFF'} sigma={args.retinex_sigma:.1f} gain={args.retinex_gain:.0f}",
            (20, frame_h - 110),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (180, 255, 200),
            2,
            cv2.LINE_AA,
        )

    def upload_snapshot(frame) -> str | None:
        ok, buf = cv2.imencode(".jpg", frame)
        if not ok:
            return None
        snapshot_dir = Path(args.snapshot_dir)
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        filename = f"snapshot_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.jpg"
        local_path = snapshot_dir / filename
        local_path.write_bytes(buf.tobytes())
        try:
            files = {"file": (filename, buf.tobytes(), "image/jpeg")}
            r = requests.post(f"{args.backend_url.rstrip('/')}/upload-image", files=files, timeout=8)
            if r.ok:
                data = r.json()
                return str(data.get("url") or "")
        except Exception as e:
            print(f"[SNAPSHOT] upload failed: {e}")
        return None

    def emit_events(detections, frame) -> None:
        if not detections:
            return
        image_url = upload_snapshot(frame) if not args.no_snapshot else None
        ts = datetime.now(timezone.utc).isoformat()
        total = len(detections)
        for idx, det in enumerate(detections, start=1):
            line = (
                f"{ts} | det={idx}/{total} | animal={det['animal']} | raw={det['raw_label']} | "
                f"conf={det['conf']:.2f} | cam_lat={cam_lat} | cam_lon={cam_lon} | "
                f"distance_m={None if det['distance_m'] is None else round(det['distance_m'], 2)} | "
                f"bearing_deg={round(det['bearing_deg'], 2)} | "
                f"animal_lat={det['animal_lat']} | animal_lon={det['animal_lon']} | device={args.device_id} | "
                f"image_url={image_url or ''}"
            )
            print(line)
            append_log(args.log_file, line)
            send_event(
                args.backend_url,
                det["animal"],
                det["conf"],
                det["animal_lat"],
                det["animal_lon"],
                cam_lat,
                cam_lon,
                det["distance_m"],
                det["bearing_deg"],
                det["raw_label"],
                args.device_id,
                last_location_source,
                last_location_refresh_ts,
                last_location_note,
                image_url=image_url,
            )
        if unknown_label_counts:
            tops = sorted(unknown_label_counts.items(), key=lambda x: x[1], reverse=True)[:5]
            print(f"[WARN] Unmapped detector labels seen: {tops}")

    last_alert_ts = 0.0

    window_name = "Laptop Wildlife Detector"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)

    if input_mode == "image":
        image_path = Path(args.image_path) if args.image_path else prompt_path("image")
        frame = cv2.imread(str(image_path))
        if frame is None:
            raise RuntimeError(f"Unable to read image: {image_path}")
        refresh_location(time.time())
        detections, inference_source = detect_on_frame(
            frame,
            model,
            allowed_class_ids,
            normalized_project_classes,
            args,
            animal_width_m,
            cam_lat,
            cam_lon,
            unknown_label_counts,
        )
        render_overlay(frame, detections, inference_source)
        emit_events(detections, frame)
        display_frame = resize_to_fit(frame, args.display_width, args.display_height)
        cv2.imshow(f"{window_name} (Image)", display_frame)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
        return

    if input_mode == "video":
        video_path = Path(args.video_path) if args.video_path else prompt_path("video")
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video: {video_path}")
    elif input_mode == "youtube":
        youtube_url = args.youtube_url or prompt_text("YouTube video URL")
        stream_url = resolve_youtube_stream(youtube_url)
        cap = cv2.VideoCapture(stream_url)
        if not cap.isOpened():
            raise RuntimeError("Cannot open YouTube stream. Install `yt-dlp` or check the URL.")
    else:
        cap = cv2.VideoCapture(args.camera_index)
        if not cap.isOpened():
            raise RuntimeError("Cannot open webcam. Try --camera-index 1")

    paused = False
    last_frame = None

    while True:
        now = time.time()
        refresh_location(now)

        if not paused or last_frame is None:
            ok, frame = cap.read()
            if not ok:
                break
            last_frame = frame
        else:
            frame = last_frame

        detections, inference_source = detect_on_frame(
            frame,
            model,
            allowed_class_ids,
            normalized_project_classes,
            args,
            animal_width_m,
            cam_lat,
            cam_lon,
            unknown_label_counts,
        )

        render_overlay(frame, detections, inference_source)

        if detections and (now - last_alert_ts >= args.cooldown):
            emit_events(detections, frame)
            last_alert_ts = now

        display_frame = resize_to_fit(frame, args.display_width, args.display_height)
        cv2.putText(
            display_frame,
            "Controls: space=play/pause, q=quit",
            (20, max(30, display_frame.shape[0] - 10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (240, 240, 240),
            2,
            cv2.LINE_AA,
        )
        cv2.imshow(window_name, display_frame)
        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord(" "):
            paused = not paused

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
