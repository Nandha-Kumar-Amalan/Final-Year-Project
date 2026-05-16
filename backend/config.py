from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "Wild Animal Intrusion Backend")
    app_version: str = os.getenv("APP_VERSION", "2.0.0")
    db_path: str = os.getenv("DB_PATH", "events.db")
    allow_origins: str = os.getenv("ALLOW_ORIGINS", "*")


settings = Settings()
