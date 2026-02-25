from pydantic import computed_field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    keycloak_base_url: str
    keycloak_realm: str
    keycloak_client_id: str

    @computed_field
    @property
    def keycloak_realm_url(self) -> str:
        return f"{self.keycloak_base_url}/realms/{self.keycloak_realm}"

    class Config:
        env_file = ".env.local"


settings = Settings()
