import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

DRY_RUN: bool = os.getenv("DRY_RUN", "false").lower() == "true"


@dataclass(frozen=True)
class Config:
    pinterest_access_token: str
    pinterest_board_id: str
    brand_name: str
    post_limit: int
    check_interval_hours: int
    database_path: str


def load_config() -> Config:
    token = os.getenv("PINTEREST_ACCESS_TOKEN", "")
    board_id = os.getenv("PINTEREST_BOARD_ID", "")
    brand_name = os.getenv("BRAND_NAME", "")

    if not brand_name:
        raise ValueError("BRAND_NAME не задан в .env")
    if not DRY_RUN:
        if not token:
            raise ValueError("PINTEREST_ACCESS_TOKEN не задан в .env")
        if not board_id:
            raise ValueError("PINTEREST_BOARD_ID не задан в .env")

    return Config(
        pinterest_access_token=token,
        pinterest_board_id=board_id,
        brand_name=brand_name,
        post_limit=int(os.getenv("POST_LIMIT", "5")),
        check_interval_hours=int(os.getenv("CHECK_INTERVAL_HOURS", "6")),
        database_path=os.getenv("DATABASE_PATH", "posted_items.db"),
    )
