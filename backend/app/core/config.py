from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Configuración global de la aplicación."""

    # Base de datos
    DATABASE_URL: str

    # Seguridad
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # App
    APP_NAME: str = "SISCAP Web"
    APP_VERSION: str = "6.0.0"
    DEBUG: bool = True
    SS_MINUTOS_RELEVO: int = Field(default=15, ge=6, le=1440)
    SS_VIGILAR_PLAZOS: bool = True
    SS5_MODO: Literal["apagado", "simulado", "real"] = "apagado"
    ENVIRONMENT: Literal["production", "development", "test"] = "development"

    # Importación masiva (NUEVO)
    UPLOAD_DIR: str = "/app/uploads"
    MAX_UPLOAD_SIZE_MB: int = 10

    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"
        hide_input_in_errors = True

    @model_validator(mode="after")
    def validar_produccion(self) -> Self:
        if self.ENVIRONMENT == "production":
            if self.DEBUG or not self.DATABASE_URL.startswith(("postgresql://", "postgresql+psycopg2://")):
                raise ValueError("Producción requiere PostgreSQL y DEBUG=false")
            if len(self.SECRET_KEY.strip()) < 32:
                raise ValueError("SECRET_KEY debe tener al menos 32 caracteres")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
