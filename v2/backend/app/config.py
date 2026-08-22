from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='BK2_', env_file='.env')

    database_url: str = 'postgresql+psycopg://bricktracker:bricktracker@postgres:5432/bricktracker_v2'
    session_secret: str = 'change-me'
    cors_origins: list[str] = ['http://localhost:5173']
    brickset_api_key: str = ''


settings = Settings()
