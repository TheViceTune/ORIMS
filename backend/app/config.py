from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    database_url: str = "mysql+pymysql://orims:orims_pw@db:3306/orims"
    jwt_secret: str = "dev-secret"
    jwt_expire_minutes: int = 120

settings = Settings()
