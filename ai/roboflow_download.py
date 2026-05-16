from pathlib import Path
import os
import shutil

import pillow_heif
if not hasattr(pillow_heif, "register_avif_opener") and hasattr(
    pillow_heif, "register_heif_opener"
):
    pillow_heif.register_avif_opener = pillow_heif.register_heif_opener

from roboflow import Roboflow
from ultralytics import YOLO
import yaml


# API key: prefer env var, fallback to provided value.
API_KEY = os.getenv("ROBOFLOW_API_KEY", "Opw1dF0nNstScVktgr7o")

# Workspace / project / version
WORKSPACE = "animaldetection-nfowv"
PROJECT = "animal_detection-nrhvp"
VERSION = 8
EPOCHS = 10

AI_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = AI_DIR.parent
DATASET_DIR = PROJECT_ROOT / "dataset"
AI_DATA_YAML = AI_DIR / "data.yaml"
RUNS_DIR = AI_DIR / "runs"
MODEL_PATH = AI_DIR / "yolov8n.pt"


def copy_dataset_to_fixed_dir(source_dir: Path, target_dir: Path) -> Path:
    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.copytree(source_dir, target_dir)
    return target_dir


def cleanup_download_dir(download_dir: Path, stable_dir: Path) -> None:
    if download_dir == stable_dir:
        return

    if download_dir.exists() and PROJECT_ROOT in download_dir.parents:
        shutil.rmtree(download_dir)


def rewrite_data_yaml(dataset_dir: Path) -> Path:
    data_yaml = dataset_dir / "data.yaml"
    if not data_yaml.exists():
        raise FileNotFoundError(f"data.yaml not found at {data_yaml}")

    with data_yaml.open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle)

    for split in ("train", "val", "test"):
        split_path = config.get(split)
        if split_path:
            split_parts = [part for part in Path(split_path).parts if part not in ("..", ".")]
            config[split] = str((dataset_dir / Path(*split_parts)).resolve())

    config["path"] = str(dataset_dir.resolve())

    with data_yaml.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(config, handle, sort_keys=False)

    shutil.copyfile(data_yaml, AI_DATA_YAML)
    return data_yaml


# Download dataset in YOLOv8 format
rf = Roboflow(api_key=API_KEY)
project = rf.workspace(WORKSPACE).project(PROJECT)
downloaded_dataset = project.version(VERSION).download("yolov8")
downloaded_dir = Path(downloaded_dataset.location).resolve()

stable_dataset_dir = copy_dataset_to_fixed_dir(downloaded_dir, DATASET_DIR)
cleanup_download_dir(downloaded_dir, stable_dataset_dir)
data_yaml = rewrite_data_yaml(stable_dataset_dir)

print(f"Dataset version {VERSION} stored in {stable_dataset_dir}")
print(f"Copied {data_yaml} -> {AI_DATA_YAML}")

# Train with a valid YOLOv8 checkpoint and keep outputs inside ai/runs
model = YOLO(str(MODEL_PATH))
model.train(
    data=str(data_yaml),
    epochs=EPOCHS,
    project=str(RUNS_DIR),
    name=f"{PROJECT}-v{VERSION}",
    exist_ok=True,
)
