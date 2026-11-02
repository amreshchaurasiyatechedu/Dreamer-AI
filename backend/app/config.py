from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "Dreamer AI"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    upload_dir: str = "./data/uploads"
    export_dir: str = "./data/exports"
    font_cache_dir: str = "./data/fonts"
    render_timeout_seconds: int = Field(default=43200, ge=60, le=172800)
    max_upload_mb: int = 500
    database_url: str = "sqlite:///./data/dreamer.db"
    auth_secret: str = ""
    auth_cookie_secure: bool = False
    auth_cookie_samesite: str = "lax"
    session_days: int = 14
    password_reset_minutes: int = 30
    frontend_base_url: str = "http://127.0.0.1:5173"
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True
    s3_endpoint_url: str = ""
    s3_region: str = "ap-south-1"
    s3_bucket: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_presign_expiry_seconds: int = 900
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    admin_emails: str = ""
    transcription_provider: str = "local"
    whisper_model: str = "small"
    whisper_device: str = "auto"
    whisper_compute_type: str = "int8"
    openai_api_key: str = ""
    openai_transcription_model: str = "whisper-1"
    openai_diarization_model: str = "gpt-4o-transcribe-diarize"
    openai_caption_model: str = "gpt-4o-mini"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
