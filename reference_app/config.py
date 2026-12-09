import os

from pydantic import BaseModel


class Defects(BaseModel):
    stale_overwrite: bool = False
    patient_join: bool = False
    quantity_factor: bool = False
    omit_page: bool = False
    code_dedup: bool = False
    lost_provenance: bool = False


class Settings(BaseModel):
    database_url: str = os.getenv(
        "FRK_DATABASE_URL", "postgresql://frk:synthetic-only@localhost:54329/frk"
    )
    redis_url: str = os.getenv("FRK_REDIS_URL", "redis://localhost:63799/0")
    provider_url: str = os.getenv("FRK_PROVIDER_URL", "http://localhost:8089")
    test_control: bool = os.getenv("FRK_TEST_CONTROL", "0") == "1"
    stream: str = "frk:resources"
    group: str = "normalizers"
