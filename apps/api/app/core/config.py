from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://chess:chess@localhost:5432/chess_coach"
    session_days: int = 30
    cookie_secure: bool = False
    # Rejestracja jest otwarta tylko dopóki w bazie nie ma żadnego użytkownika,
    # chyba że ALLOW_REGISTRATION=true.
    allow_registration: bool = False

    # Chess.com prosi o rozpoznawalny User-Agent z kontaktem.
    http_user_agent: str = "PersonalChessCoach/0.1 (self-hosted; contact: set HTTP_USER_AGENT)"
    http_timeout_s: float = 60.0

    stockfish_path: str = "stockfish"
    engine_threads: int = 2
    engine_hash_mb: int = 256
    engine_nodes_pass1: int = 1_000_000
    engine_nodes_pass2: int = 5_000_000
    engine_multipv_pass2: int = 3

    chesscom_sync_interval_min: int = 360
    lichess_sync_interval_min: int = 60
    worker_poll_s: float = 2.0

    # Etap 2: trener AI. Klucz tylko w .env po stronie serwera. Bez klucza aplikacja działa,
    # a funkcje wymagające Claude zwracają 503 z informacją, co ustawić.
    anthropic_api_key: SecretStr | None = None
    coach_model: str = "claude-opus-5-5"
    coach_effort: str = "medium"  # low | medium | high
    coach_timeout_s: float = 180.0
    # Silnik w trenerze: ocena ruchu, który wybrałeś (mniej węzłów niż analiza partii - liczy się czas odpowiedzi).
    training_nodes: int = 400_000
    training_accept_loss: float = 5.0  # ruch zaliczony, jeśli traci najwyżej tyle punktów win% względem najlepszego


@lru_cache
def get_settings() -> Settings:
    return Settings()
