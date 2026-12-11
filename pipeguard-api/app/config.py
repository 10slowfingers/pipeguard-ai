from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://pipeguard:pipeguard_secret@localhost:5432/pipeguard"
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    decision_model: str = "gemini-decision-1"
    repair_model: str = "meta/muse-ember-1.1:free"
    local_repair_base_url: str = "http://host.docker.internal:11434/v1"
    local_repair_model: str = "muse-glimmer"
    local_repair_api_key: str = "local-no-key"
    pipeguard_ingest_key: str = ""
    pipeguard_admin_token: str = ""
    dbt_project_dir: str = "../dbt_project"
    sandbox_tmp_dir: str = "/tmp/pipeguard-sandbox"
    max_concurrent_sandbox_runs: int = 2
    policy_yaml_path: str = "../policies/pipeguard_policy.yaml"
    confidence_threshold: float = 0.85
    initial_autonomy_mode: str = "COPILOT"
    decision_timeout_sec: float = 0.35
    relate_store_path: str = ":memory:"


settings = Settings()
