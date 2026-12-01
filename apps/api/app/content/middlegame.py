"""Gra środkowa: 10 zasad z pytaniem kontrolnym. Bez wariantów - konkretne ruchy pochodzą tylko z silnika
i z Twoich partii (pozycje z błędami pozycyjnymi w grze środkowej)."""

from __future__ import annotations

PRINCIPLES: list[dict] = [
    {
        "key": "evaluation",
        "title": "Ocena pozycji",
        "rule": "Zanim wybierzesz plan, porównaj: materiał, bezpieczeństwo królów, aktywność figur, struktura pionów, przestrzeń.",
        "question": "Która z pięciu rzeczy jest teraz najważniejsza i kto ma w niej przewagę?",
    },
    {
        "key": "plan",
        "title": "Tworzenie planu",
        "rule": "Plan wynika z oceny: grasz tam, gdzie masz przewagę, i poprawiasz to, co jest u Ciebie najsłabsze.",
        "question": "Co chcę osiągnąć w najbliższych 3-5 ruchach i jaki jest pierwszy krok?",
    },
    {
        "key": "center",
        "title": "Walka o centrum",
        "rule": "Figury w centrum kontrolują więcej pól. Nie otwieraj centrum, gdy Twój król jest tam jeszcze.",
        "question": "Czy pchnięcie piona w centrum otworzy grę dla mnie, czy dla przeciwnika?",
    },
    {
        "key": "activity",
        "title": "Aktywność figur",
        "rule": "Figura, która nic nie atakuje i niczego nie broni, gra jak figura mniej.",
        "question": "Ile pól kontroluje moja najgorsza figura i gdzie kontrolowałaby najwięcej?",
    },
    {
        "key": "weak-squares",
        "title": "Słabe pola",
        "rule": "Pole, którego przeciwnik nie może już obronić pionem, to idealne miejsce na Twojego skoczka.",
        "question": "Które pole w obozie przeciwnika nie może być zaatakowane pionem?",
    },
    {
        "key": "pawn-structure",
        "title": "Struktury pionów",
        "rule": "Piony nie wracają. Każde pchnięcie zostawia słabe pola za sobą. Izolowane, zdwojone i cofnięte piony to cele.",
        "question": "Jaką słabość tworzy ten ruch pionem i czy przeciwnik może ją wykorzystać?",
    },
    {
        "key": "king-attack",
        "title": "Atak na króla",
        "rule": "Atakuj, gdy masz więcej figur przy królu przeciwnika niż on ma obrońców. Otwieranie linii jest ważniejsze niż materiał.",
        "question": "Ile moich figur bierze udział w ataku, a ile figur broni króla?",
    },
    {
        "key": "space",
        "title": "Przewaga przestrzeni",
        "rule": "Mając więcej miejsca, unikaj wymian - przeciwnikowi brakuje pól dla figur. Mając mniej miejsca, wymieniaj.",
        "question": "Kto ma mniej miejsca i czy ta wymiana mu pomaga?",
    },
    {
        "key": "exchanges",
        "title": "Wymiana figur",
        "rule": "Wymieniaj figury, gdy masz przewagę materialną albo gdy pozbywasz się dobrej figury przeciwnika za swoją złą.",
        "question": "Która figura przeciwnika gra najlepiej i czy mogę ją wymienić na swoją najsłabszą?",
    },
    {
        "key": "worst-piece",
        "title": "Popraw najgorszą figurę",
        "rule": "Gdy nie ma taktyki ani jasnego planu - znajdź swoją najgorzej ustawioną figurę i popraw ją.",
        "question": "Która moja figura stoi najgorzej i na jakie pole ją przeprowadzić?",
    },
]
