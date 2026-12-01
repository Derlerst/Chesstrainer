from contextlib import contextmanager

from fastapi import HTTPException

from app.coach.llm import CoachLLM, CoachRefused, CoachUnavailable
from app.coach.service import CoachValidationError, NotEnoughData

NO_KEY = (
    "Trener AI nie jest skonfigurowany: dopisz ANTHROPIC_API_KEY=... do pliku .env na serwerze "
    "i zrestartuj usługę api (docker compose up -d api)."
)


def require_llm(llm: CoachLLM | None) -> CoachLLM:
    if llm is None:
        raise HTTPException(503, NO_KEY)
    return llm


@contextmanager
def coach_errors():
    try:
        yield
    except NotEnoughData as exc:
        raise HTTPException(409, str(exc)) from exc
    except CoachUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except (CoachRefused, CoachValidationError) as exc:
        raise HTTPException(502, str(exc)) from exc
