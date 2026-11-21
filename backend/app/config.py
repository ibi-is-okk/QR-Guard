from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    google_safe_browsing_api_key: str = ""
    openphish_feed_url: str = "https://openphish.com/feed.txt"
    urlhaus_auth_key: str = ""
    cors_origins: str = "http://localhost:5173"
    request_timeout_seconds: float = 5.0
    max_redirects: int = 5
    max_response_bytes: int = 1_048_576
    model_config = SettingsConfigDict(env_file="backend/.env", extra="ignore", case_sensitive=False)

    @property
    def allowed_origins(self):
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

@lru_cache
def get_settings():
    return Settings()
