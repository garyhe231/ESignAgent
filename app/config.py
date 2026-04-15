from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./esignagent.db"
    UPLOAD_DIR: str = "uploads"
    OUTPUT_DIR: str = "outputs"
    RENDER_ZOOM: float = 2.0

    class Config:
        env_file = ".env"


settings = Settings()
