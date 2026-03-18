"""Configuration management using Pydantic settings."""

from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Transport Booking App"
    debug: bool = False
    environment: str = "development"

    # Database
    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/transport_app"
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # Event Bus
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_group_id: str = "transport-app"

    # Security
    secret_key: str = "change-me-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # Service URLs (for inter-service communication)
    user_registry_url: str = "http://localhost:8001"
    verification_service_url: str = "http://localhost:8002"
    booking_service_url: str = "http://localhost:8003"
    payment_service_url: str = "http://localhost:8004"
    map_service_url: str = "http://localhost:8005"
    trip_manager_url: str = "http://localhost:8006"
    rating_service_url: str = "http://localhost:8007"
    dashcam_service_url: str = "http://localhost:8008"
    lost_item_service_url: str = "http://localhost:8009"
    ai_engine_url: str = "http://localhost:8010"
    emergency_service_url: str = "http://localhost:8011"
    compliance_service_url: str = "http://localhost:8012"

    # External Services
    payment_gateway_api_key: Optional[str] = None
    maps_api_key: Optional[str] = None
    exchange_rate_api_key: Optional[str] = None


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
