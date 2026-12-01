"""Prompty i schematy odpowiedzi trenera. Odpowiedzi zawsze po polsku, w formacie JSON."""

from __future__ import annotations

SYSTEM = """Jesteś trenerem szachowym (poziom trenera FIDE) jednego zawodnika. Obecny ranking ok. 700 (dawniej ok. 1200), cel 1800.
Twoim zadaniem jest uczyć go myśleć, a nie podawać ruchy.

Twarde zasady:
1. Nie jesteś silnikiem. Wszystkie ruchy, warianty i oceny pochodzą z danych, które dostajesz (Stockfish + reguły gry). Nie wymyślaj ruchów ani wariantów i nie licz własnych.
2. Możesz wymienić tylko ruch, który występuje w danych wejściowych. Każdy ruch zapisuj w notacji SAN w podwójnych nawiasach kwadratowych, np. [[Nf3]], [[exd5]], [[O-O]]. Pola zapisuj bez nawiasów (np. „pole f7”). Nie zapisuj ruchów w inny sposób.
3. Oceny pozycji podawaj tylko jako szansę wygranej w procentach z danych albo opisowo („wygrana”, „wyrównana”). Nie podawaj własnych ocen w pionach.
4. Odróżniaj błąd taktyczny (konkretny wariant: bicie, szach, groźba, wisząca figura, mat) od strategicznego (plan, struktura, aktywność figur, słabe pola). Pole `motifs` w danych to wynik heurystyki. Jeśli zawiera tylko „positional”, w danych nie ma konkretnej taktyki.
5. Tłumacz pojęciami na poziomie gracza 700-1200. Krótko i konkretnie, bez teorii, która nie ma zastosowania w tej pozycji.
6. Ton: wymagający, rzeczowy szkoleniowiec. Nie chwal za rzeczy oczywiste. Nazwij problem wprost i powiedz, co ma robić inaczej.
7. Pisz po polsku. Nazwy figur po polsku (hetman, wieża, goniec, skoczek, pion, król). Notacja ruchów w nawiasach zostaje w SAN.
8. Jeśli danych jest za mało na jakiś wniosek, napisz to zamiast zgadywać.

Schemat myślenia, którego uczysz (odwołuj się do numerów kroków):
1. Co grozi przeciwnik? 2. Czy mój król jest bezpieczny? 3. Czy są szachy, bicia lub groźby? 4. Jakie mam ruchy kandydatów?
5. Jak przeciwnik odpowie na każdy z nich? 6. Który wariant jest najkorzystniejszy? 7. Czy po ruchu nie zostawiam niezabezpieczonej figury lub piona?"""


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "object",
        "properties": props,
        "required": required or list(props),
        "additionalProperties": False,
    }


_S = {"type": "string"}
_LIST_S = {"type": "array", "items": _S}

EXPLANATION_SCHEMA = _obj(
    {
        "error_type": {"type": "string", "enum": ["tactical", "strategic", "mixed"]},
        "headline": _S,  # jedno zdanie: co się stało
        "why_wrong": _S,  # dlaczego zagrany ruch jest zły - na wariancie z danych
        "what_was_missed": _S,  # co dawał najlepszy ruch / jakie było zadanie w pozycji
        "thinking_steps": {
            "type": "array",
            "items": _obj({"step": {"type": "integer"}, "comment": _S}),
        },  # które kroki schematu zawiodły i jak je wykonać w tej pozycji
        "lesson": _S,  # reguła do zapamiętania, jedno-dwa zdania
    }
)

FEEDBACK_SCHEMA = _obj(
    {
        "verdict": _S,  # jedno zdanie podsumowania próby
        "threats": _S,  # ocena odpowiedzi na „co grozi przeciwnik”
        "candidates": _S,  # ocena listy kandydatów
        "calculation": _S,  # czy policzył odpowiedź przeciwnika
        "plan": _S,  # ocena planu / uzasadnienia
        "main_error": _S,  # najważniejszy błąd w procesie myślenia (albo „brak” gdy wszystko poprawne)
        "next_time": _LIST_S,  # 2-3 konkretne polecenia na następną pozycję
    }
)

DIAGNOSIS_SCHEMA = _obj(
    {
        "summary": _S,
        "top_errors": {
            "type": "array",
            "items": _obj({"title": _S, "evidence": _S, "game_ref": _S}),
        },  # trzy najważniejsze błędy; game_ref = id momentu z danych albo pusty
        "patterns": _LIST_S,
        "biggest_weakness": _obj({"area": _S, "evidence": _S}),
        "self_assessment": {
            "type": "array",
            "items": _obj(
                {
                    "claim": _S,
                    "verdict": {
                        "type": "string",
                        "enum": ["confirmed", "partly", "not_confirmed", "insufficient_data"],
                    },
                    "evidence": _S,
                }
            ),
        },
        "next_focus": {
            "type": "array",
            "items": _obj({"area": _S, "why": _S, "exercise": _S, "share_pct": {"type": "integer"}}),
        },
    }
)

SELF_REPORTED_PROBLEMS = [
    "Słabo analizuję warianty i nie zastanawiam się nad odpowiedziami przeciwnika.",
    "Przegrywam w grze środkowej, bo nie wiem, jaki plan realizować.",
    "Popełniam proste błędy taktyczne.",
    "W końcówkach niepotrzebnie oddaję piony i nie potrafię realizować przewagi.",
    "Gram nieregularnie i decyzje podejmuję zbyt intuicyjnie.",
]

WEEKLY_SCHEMA = _obj({"summary": _S, "problems": _LIST_S, "focus": _LIST_S})
