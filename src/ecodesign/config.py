from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ECODESIGN_", env_file=".env", extra="ignore")

    database_url: str = "postgresql://ecodesign:ecodesign@localhost:5434/ecodesign"
    embedding_model: str = "intfloat/multilingual-e5-small"
    reranker_model: str = "BAAI/bge-reranker-v2-m3-int8"
    model_cache: str = ".cache/models"
    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("")
