"""Repertuar debiutowy: solidne, logiczne systemy na poziom 700-1800.

Każda linia jest sprawdzana w testach (legalność, python-chess). Przy tworzeniu każdy ruch repertuaru
przeszedł kontrolę Stockfishem (strata względem najlepszego ruchu < 0,3 piona, ocena końcowa
w granicach normy dla danego debiutu). Zmiany w liniach wymagają ponownej weryfikacji.

Zasada: mało wariantów, dużo zrozumienia. Linie kończą się, gdy zaczyna się gra środkowa.
"""

from __future__ import annotations

CONTENT_VERSION = 1

OPENINGS: list[dict] = [
    # ------------------------------------------------------------------ BIAŁE
    {
        "key": "italian",
        "color": "white",
        "name": "Partia włoska (spokojny system z c3 i d3)",
        "eco": "C50-C55",
        "summary": "Szybki rozwój, roszada, potem powolne przygotowanie d4 albo ataku na skrzydle królewskim. "
        "Mało teorii, dużo typowych manewrów.",
        "ideas": [
            "Goniec na c4 celuje w f7 - najsłabszy punkt czarnych na początku partii.",
            "c3 przygotowuje d4 i daje gońcowi odwrót na b3 i c2.",
            "d3 zamiast d4: najpierw rozwój i roszada, centrum otwierasz dopiero, gdy jesteś gotowy.",
        ],
        "plans": [
            "Manewr skoczka b1-d2-f1-g3: skoczek trafia na skrzydło królewskie, a wieża e1 i goniec c1 zyskują linie.",
            "h3 odbiera czarnym pole g4 dla gońca i skoczka.",
            "Gdy wszystkie figury są rozwinięte - pchnięcie d4 i walka o centrum.",
        ],
        "structures": [
            "Centrum e4+d3 przeciw e5+d6: zamknięte, wygrywa ten, kto lepiej przegrupuje figury.",
            "Po d4 i wymianie na d4: otwarta linia e, liczy się aktywność wież.",
        ],
        "typical_mistakes": [
            "Wczesny atak hetmanem bez rozwoju lekkich figur - przeciwnik zyskuje tempa.",
            "Zbyt wczesne d4, gdy król stoi jeszcze w centrum.",
            "Zapominanie o groźbie ...Na5 na gońca c4 (odpowiedź: Bb5 albo Bb3).",
        ],
        "middlegame": "Po manewrze Nbd2-f1-g3 typowe plany to d4 w centrum albo Nh4-f5 i atak na króla. "
        "Czarne zwykle szukają ...d5 albo ...b5; zanim wykonasz plan, sprawdź, czy nie otwierasz gry dla nich.",
        "lines": [
            {
                "key": "italian-main",
                "name": "Giuoco Pianissimo: 3...Bc5",
                "kind": "main",
                "moves": "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d3 d6 O-O O-O Re1 a6 Bb3 Ba7 h3 h6 Nbd2 Re8 Nf1",
                "comment": "Klasyczny układ: cofasz gońca na b3, zanim czarne zagrają ...Na5, i prowadzisz skoczka na g3.",
            },
            {
                "key": "italian-two-knights",
                "name": "Obrona dwóch skoczków: 3...Nf6",
                "kind": "main",
                "moves": "e4 e5 Nf3 Nc6 Bc4 Nf6 d3 Be7 O-O O-O Re1 d6 c3 Na5 Bb5 a6 Ba4 b5 Bc2 c5 Nbd2",
                "comment": "4.d3 bez ryzykownych wariantów. Na ...Na5 goniec idzie b5-a4-c2 i zostaje na długiej przekątnej.",
            },
            {
                "key": "italian-hungarian",
                "name": "Obrona węgierska: 3...Be7",
                "kind": "sideline",
                "moves": "e4 e5 Nf3 Nc6 Bc4 Be7 d4 exd4 Nxd4 Nf6 Nc3 O-O O-O",
                "comment": "Bierne ustawienie czarnych pozwala od razu zagrać d4 i zająć centrum.",
            },
        ],
    },
    {
        "key": "e5-others",
        "color": "white",
        "name": "Inne odpowiedzi na 2.Nf3: Petrow i Philidor",
        "eco": "C41-C43",
        "summary": "Przeciw obronie Petrowa i Philidora: spokojny rozwój i przewaga przestrzeni w centrum.",
        "ideas": [
            "W obronie Petrowa nie kopiuj ruchów przeciwnika - najpierw cofnij skoczka z e5.",
            "Przeciw Philidorowi d4 od razu zajmuje centrum i ogranicza czarne.",
        ],
        "plans": [
            "Roszada, wieża na e1 i nacisk na linii e.",
            "W Philidorze: a4 odbiera czarnym ...b5, potem spokojne przegrupowanie.",
        ],
        "structures": ["Symetryczne centrum w Petrowie, przewaga przestrzeni (pion d4 przeciw d6) w Philidorze."],
        "typical_mistakes": [
            "W Petrowie po 3...Nxe4?! nie bij od razu na f7 - Qe2 wygrywa materiał.",
            "Zbyt szybkie wymiany - w Philidorze to czarne mają mniej miejsca, nie ułatwiaj im gry.",
        ],
        "middlegame": "Gra o niewielką, trwałą przewagę: lepsze figury i więcej miejsca. Bez pośpiechu.",
        "lines": [
            {
                "key": "petrov",
                "name": "Obrona Petrowa: 2...Nf6",
                "kind": "main",
                "moves": "e4 e5 Nf3 Nf6 Nxe5 d6 Nf3 Nxe4 d4 d5 Bd3 Nc6 O-O Be7 Re1",
                "comment": "Najpierw 3...d6 i cofnięcie skoczka. Potem d4, Bd3, roszada i nacisk na skoczka e4.",
            },
            {
                "key": "petrov-trap",
                "name": "Pułapka: 3...Nxe4? 4.Qe2",
                "kind": "trap",
                "moves": "e4 e5 Nf3 Nf6 Nxe5 Nxe4 Qe2 Qe7 Qxe4 d6 d4 dxe5 dxe5",
                "comment": "Częsty błąd na Twoim poziomie: kopiowanie ruchów. Związanie na linii e wygrywa piona.",
            },
            {
                "key": "philidor",
                "name": "Obrona Philidora: 2...d6",
                "kind": "main",
                "moves": "e4 e5 Nf3 d6 d4 Nf6 Nc3 Nbd7 Bc4 Be7 O-O O-O Re1 c6 a4",
                "comment": "Naturalny rozwój. Goniec c4 i wieża e1 naciskają na f7 i e5.",
            },
        ],
    },
    {
        "key": "alapin",
        "color": "white",
        "name": "Obrona sycylijska: wariant Alapina (2.c3)",
        "eco": "B22",
        "summary": "2.c3 przygotowuje d4 i omija ogromną teorię otwartej sycylijskiej.",
        "ideas": [
            "Cel: pełne centrum pionami c3+d4.",
            "Po wymianie na d4 powstaje często izolowany pion d4 - aktywne figury rekompensują słabość.",
        ],
        "plans": [
            "Szybki rozwój, roszada, wieże na c1 i d1/e1.",
            "Przy izolowanym pionie: atak na skrzydle królewskim i ewentualnie przełom d5.",
        ],
        "structures": ["Izolowany pion d4 (po ...cxd4 cxd4).", "Zamknięte centrum po e5 w wariancie 2...Nf6."],
        "typical_mistakes": [
            "Wymiana figur przy izolowanym pionie - w końcówce pion d4 staje się słabością.",
            "W wariancie 2...Nf6 zbyt wczesne wypady hetmanem zamiast rozwoju.",
        ],
        "middlegame": "Z izolowanym pionem graj aktywnie i nie wymieniaj figur bez powodu.",
        "lines": [
            {
                "key": "alapin-d5",
                "name": "2...d5 3.exd5 Qxd5",
                "kind": "main",
                "moves": "e4 c5 c3 d5 exd5 Qxd5 d4 Nf6 Nf3 e6 Be2 Nc6 O-O cxd4 cxd4 Be7 Nc3",
                "comment": "Skoczek c3 z tempem atakuje hetmana. Powstaje typowa pozycja z izolowanym pionem d4.",
            },
            {
                "key": "alapin-nf6",
                "name": "2...Nf6 3.e5 Nd5",
                "kind": "main",
                "moves": "e4 c5 c3 Nf6 e5 Nd5 d4 cxd4 Nf3 Nc6 cxd4 d6 Bc4 Nb6 Bb5",
                "comment": "Pion e5 daje przestrzeń. Goniec z tempem przegania skoczka i wiąże drugiego.",
            },
        ],
    },
    {
        "key": "french-exchange",
        "color": "white",
        "name": "Obrona francuska: wariant wymienny",
        "eco": "C01",
        "summary": "Symetryczna struktura, prosta gra figurami. Bez zamkniętych pozycji typowych dla francuskiej.",
        "ideas": ["Rozwój figur na naturalne pola i roszada.", "Związanie Bg5 skoczka f6."],
        "plans": ["Wieża na e1, walka o linię e i pole e5.", "Manewr skoczka d2-f1-g3 albo e5."],
        "structures": ["Symetryczne piony d4/d5, otwarta linia e."],
        "typical_mistakes": ["Pasywna gra 'na remis' - mimo symetrii trzeba walczyć o linię e."],
        "middlegame": "Kto pierwszy zajmie linię e i pole e5 skoczkiem, ten ma lepszą grę.",
        "lines": [
            {
                "key": "french-exchange",
                "name": "3.exd5 exd5",
                "kind": "main",
                "moves": "e4 e6 d4 d5 exd5 exd5 Nf3 Nf6 Bd3 Bd6 O-O O-O Bg5 c6 Nbd2 Bg4 c3",
                "comment": "Spokojny rozwój. c3 zabezpiecza pion d4 i daje gońcowi pole c2.",
            }
        ],
    },
    {
        "key": "caro-white",
        "color": "white",
        "name": "Obrona Caro-Kann (białymi): wariant zaawansowany",
        "eco": "B12",
        "summary": "3.e5 zajmuje przestrzeń. System Shorta: spokojny rozwój Nf3, Be2, roszada.",
        "ideas": ["Pion e5 odbiera czarnym pole f6 dla skoczka.", "Przewaga przestrzeni na skrzydle królewskim."],
        "plans": [
            "Roszada i manewr Nbd2-b3 przeciw pchnięciu ...c5.",
            "Później c4 albo atak pionami skrzydła królewskiego.",
        ],
        "structures": ["Łańcuch pionów d4-e5 przeciw d5-e6 (jak we francuskiej)."],
        "typical_mistakes": ["Zostawienie piona d4 bez obrony, gdy czarne zagrają ...c5."],
        "middlegame": "Broń łańcucha pionów u podstawy (d4) i graj tam, gdzie masz przestrzeń - na skrzydle królewskim.",
        "lines": [
            {
                "key": "caro-advance-w",
                "name": "3.e5 Bf5 4.Nf3",
                "kind": "main",
                "moves": "e4 c6 d4 d5 e5 Bf5 Nf3 e6 Be2 Nd7 O-O Ne7 Nbd2 h6 Nb3",
                "comment": "Skoczek na b3 kontroluje c5 i wspiera d4.",
            }
        ],
    },
    {
        "key": "scandinavian",
        "color": "white",
        "name": "Obrona skandynawska",
        "eco": "B01",
        "summary": "Rozwój z tempem na hetmana i przewaga w centrum.",
        "ideas": ["Nc3 z tempem atakuje hetmana.", "Pion d4 i szybki rozwój, zanim czarne dokończą rozwój."],
        "plans": ["Roszada i aktywne figury.", "Bd2 rozwiązuje problem związania na przekątnej a5-e1."],
        "structures": ["Pion d4 przeciw c6/e6 - przewaga przestrzeni białych."],
        "typical_mistakes": ["Nie zauważasz ...Qa5 i związania skoczka c3 przez ...Bb4."],
        "middlegame": "Graj na przewagę w rozwoju: otwieraj linie, zanim czarny król będzie bezpieczny.",
        "lines": [
            {
                "key": "scandi-qa5",
                "name": "2...Qxd5 3.Nc3 Qa5",
                "kind": "main",
                "moves": "e4 d5 exd5 Qxd5 Nc3 Qa5 d4 Nf6 Nf3 c6 Bc4 Bf5 Bd2 e6 Qe2",
                "comment": "Bd2 i Qe2 grożą ruchem skoczka z odkryciem na hetmana a5.",
            },
            {
                "key": "scandi-nf6",
                "name": "2...Nf6",
                "kind": "sideline",
                "moves": "e4 d5 exd5 Nf6 d4 Nxd5 Nf3 g6 c4 Nb6 Nc3 Bg7 h3 O-O Be3",
                "comment": "c4 przegania skoczka. Białe mają klasyczne centrum c4+d4.",
            },
        ],
    },
    {
        "key": "pirc",
        "color": "white",
        "name": "Obrona Pirca: system klasyczny",
        "eco": "B08",
        "summary": "Proste ustawienie: Nc3, Nf3, Be2, roszada. Przewaga w centrum bez ryzyka.",
        "ideas": ["Centrum e4+d4 przeciw fianchetto czarnych.", "a4 odbiera czarnym ...b5."],
        "plans": ["Wieża e1, goniec e3/f4, ewentualnie e5 w odpowiednim momencie."],
        "structures": ["Duże centrum białych; czarne atakują je pionami ...c5 albo ...e5."],
        "typical_mistakes": ["Pchnięcie e5 bez przygotowania - pion staje się celem."],
        "middlegame": "Utrzymaj centrum i rozwijaj się. Czarne muszą coś zrobić, żeby nie zostać zduszone.",
        "lines": [
            {
                "key": "pirc",
                "name": "3.Nc3 g6 4.Nf3",
                "kind": "main",
                "moves": "e4 d6 d4 Nf6 Nc3 g6 Nf3 Bg7 Be2 O-O O-O c6 a4",
                "comment": "Klasyczny rozwój i a4 przeciw ...b5.",
            }
        ],
    },
    # ------------------------------------------------------------------ CZARNE
    {
        "key": "caro-kann",
        "color": "black",
        "name": "Obrona Caro-Kann (na 1.e4)",
        "eco": "B10-B19",
        "summary": "Solidna obrona: najpierw ...c6, potem ...d5. Goniec c8 wychodzi przed łańcuch pionów.",
        "ideas": [
            "...c6 przygotowuje ...d5 bez osłabiania struktury.",
            "Goniec c8 wychodzi na f5/g4 zanim zagrasz ...e6 - to rozwiązuje główny problem francuskiej.",
            "Zdrowa struktura pionów - dobre końcówki.",
        ],
        "plans": [
            "Rozwój, roszada (często długa po stronie białych w wariancie klasycznym), potem ...c5 albo ...e5.",
            "W wariancie zaawansowanym atak na łańcuch u podstawy: ...c5.",
            "W wariancie Panowa gra przeciw izolowanemu pionowi białych: blokada na d5.",
        ],
        "structures": [
            "Klasyczny: piony c6-e6 przeciw d4, solidna pozycja.",
            "Zaawansowany: łańcuch d5-e6 przeciw d4-e5.",
            "Panow: izolowany pion białych na d4, Twój skoczek na d5.",
        ],
        "typical_mistakes": [
            "...e6 przed wyprowadzeniem gońca c8 - goniec zostaje zamknięty.",
            "W klasycznym: zapominanie o h4-h5 białych - goniec musi mieć pole odwrotu h7.",
            "W Panowie: wymiana na d5, która uwalnia izolowany pion.",
        ],
        "middlegame": "Najpierw bezpieczeństwo i rozwój, potem uderzenie pionem ...c5 albo ...e5 w centrum. "
        "W pozycjach z izolowanym pionem przeciwnika wymieniaj figury.",
        "lines": [
            {
                "key": "caro-classical",
                "name": "Klasyczny: 3.Nc3 dxe4 4.Nxe4 Bf5",
                "kind": "main",
                "moves": "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5 Ng3 Bg6 h4 h6 Nf3 Nd7 h5 Bh7 Bd3 Bxd3 Qxd3 e6 Bd2 Ngf6 O-O-O Be7",
                "comment": "Goniec wycofuje się na h7 przed pionem h. Po wymianie gońców spokojny rozwój i roszada.",
            },
            {
                "key": "caro-two-knights",
                "name": "Dwa skoczki: 2.Nc3 d5 3.Nf3",
                "kind": "sideline",
                "moves": "e4 c6 Nc3 d5 Nf3 Bg4 h3 Bxf3 Qxf3 Nf6 d3 e6 Be2 Nbd7 O-O Bd6",
                "comment": "Oddajesz gońca za skoczka, ale masz solidne centrum i szybki rozwój.",
            },
            {
                "key": "caro-advance",
                "name": "Zaawansowany: 3.e5 Bf5",
                "kind": "main",
                "moves": "e4 c6 d4 d5 e5 Bf5 Nf3 e6 Be2 c5 Be3 cxd4 Nxd4 Ne7 O-O Nbc6",
                "comment": "...c5 atakuje podstawę łańcucha. Skoczek e7-c6 i nacisk na e5.",
            },
            {
                "key": "caro-exchange",
                "name": "Wymienny: 3.exd5 cxd5 4.Bd3",
                "kind": "main",
                "moves": "e4 c6 d4 d5 exd5 cxd5 Bd3 Nc6 c3 Nf6 Bf4 Bg4 Qb3 Qd7 Nd2 e6 Ngf3 Bxf3 Nxf3 Bd6 Bxd6 Qxd6 O-O O-O",
                "comment": "Na Qb3 bronisz b7 hetmanem. Po wymianach plan to atak mniejszościowy ...b5-b4.",
            },
            {
                "key": "caro-panov",
                "name": "Panow: 3.exd5 cxd5 4.c4",
                "kind": "main",
                "moves": "e4 c6 d4 d5 exd5 cxd5 c4 Nf6 Nc3 e6 Nf3 Be7 cxd5 Nxd5 Bd3 Nc6 O-O O-O Re1 Bf6",
                "comment": "Białe mają izolowany pion d4. Skoczek na d5 blokuje go, goniec f6 na niego naciska.",
            },
            {
                "key": "caro-kia",
                "name": "Atak indyjski królewski: 2.d3",
                "kind": "sideline",
                "moves": "e4 c6 d3 d5 Nd2 e5 Ngf3 Bd6 g3 Nf6 Bg2 O-O O-O Re8",
                "comment": "Przeciw powolnemu ustawieniu zajmij centrum pionami d5 i e5.",
            },
        ],
    },
    {
        "key": "qgd",
        "color": "black",
        "name": "Gambit hetmański odrzucony (na 1.d4 i 2.c4)",
        "eco": "D30-D69",
        "summary": "Klasyczna, solidna obrona: ...d5, ...e6, ...Nf6, ...Be7, roszada.",
        "ideas": [
            "...e6 trzyma pion d5 - nie oddajesz centrum.",
            "Uwolnienie gry przez wymiany na d5 i ...c5 albo ...e5.",
        ],
        "plans": [
            "Tartakower: ...b6 i ...Bb7/...Be6, potem ...c5.",
            "Wymienny: manewr ...Nbd7-f8-g6 albo e6, gra na skrzydle królewskim.",
            "Katalońska: zbij na c4 i graj ...a6, ...b5, ...Bb7.",
        ],
        "structures": [
            "Struktura Carlsbad (po cxd5 exd5): białe grają atak mniejszościowy b4-b5, czarne na skrzydle królewskim.",
            "Wiszące piony c5+d5 w Tartakowerze.",
        ],
        "typical_mistakes": [
            "Zbyt wczesne ...dxc4 bez planu odzyskania przestrzeni.",
            "W wymiennym: pasywność - bez gry na skrzydle królewskim białe spokojnie atakują na hetmańskim.",
        ],
        "middlegame": "Jesteś trochę ciaśniej, więc szukaj uwalniających wymian i pchnięcia ...c5 albo ...e5.",
        "lines": [
            {
                "key": "qgd-tartakower",
                "name": "Tartakower: 5.Bg5 ... 7...b6",
                "kind": "main",
                "moves": "d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O Nf3 h6 Bh4 b6 cxd5 Nxd5 Bxe7 Qxe7 Nxd5 exd5 Rc1 Be6",
                "comment": "Wymiany uwalniają grę. Goniec e6 broni d5, potem ...c5.",
            },
            {
                "key": "qgd-exchange",
                "name": "Wymienny: 4.cxd5 exd5",
                "kind": "main",
                "moves": "d4 d5 c4 e6 Nc3 Nf6 cxd5 exd5 Bg5 c6 Qc2 Be7 e3 Nbd7 Bd3 O-O Nf3 Re8 O-O Nf8",
                "comment": "Struktura Carlsbad. Skoczek idzie d7-f8-g6/e6 i chroni króla.",
            },
            {
                "key": "qgd-catalan",
                "name": "Katalońska: 4.g3",
                "kind": "main",
                "moves": "d4 d5 c4 e6 Nf3 Nf6 g3 Be7 Bg2 O-O O-O dxc4 Qc2 a6 Qxc4 b5 Qc2 Bb7",
                "comment": "Bierzesz piona c4, a potem z tempem rozwijasz skrzydło hetmańskie.",
            },
        ],
    },
    {
        "key": "d4-systems",
        "color": "black",
        "name": "Systemy bez c4: londyński, Colle, Réti, angielska",
        "eco": "A04-A13, D02-D05",
        "summary": "To samo ustawienie: ...d5, ...Nf6, ...e6, ...c5. Mało teorii, jeden schemat.",
        "ideas": ["Ustawienie jak w gambicie hetmańskim, plus ...c5 przeciw centrum białych."],
        "plans": ["Rozwój, roszada, ...b6 i ...Bb7, potem ...Ne4 albo ...e5."],
        "structures": ["Symetryczne piony d4/d5, czarne mają ...c5 i ...e6."],
        "typical_mistakes": ["Przeciw londyńskiemu: zostawienie b7 bez obrony przy Qb3 białych."],
        "middlegame": "Spokojny rozwój. Przeciw Colle uważaj na e4 białych i atak na króla.",
        "lines": [
            {
                "key": "vs-london",
                "name": "Przeciw londyńskiemu: 2.Bf4",
                "kind": "main",
                "moves": "d4 d5 Bf4 Nf6 e3 e6 Nf3 c5 c3 Nc6 Nbd2 Bd6 Bg3 O-O Bd3 b6",
                "comment": "...Bd6 neutralizuje gońca f4. ...b6 zabezpiecza c5 i przygotowuje ...Bb7.",
            },
            {
                "key": "vs-colle",
                "name": "Przeciw Colle: 2.Nf3 i 3.e3",
                "kind": "main",
                "moves": "d4 d5 Nf3 Nf6 e3 e6 Bd3 c5 b3 Nc6 O-O Bd6 Bb2 O-O",
                "comment": "Symetryczny rozwój. Gotowość na e4 białych: ...cxd4 i ...dxe4 w odpowiednim momencie.",
            },
            {
                "key": "vs-reti",
                "name": "Przeciw Rétiemu: 1.Nf3",
                "kind": "sideline",
                "moves": "Nf3 d5 g3 Nf6 Bg2 e6 O-O Be7 d3 O-O",
                "comment": "Solidne ustawienie z ...d5 i ...e6.",
            },
            {
                "key": "vs-english",
                "name": "Przeciw angielskiej: 1.c4",
                "kind": "sideline",
                "moves": "c4 e6 Nc3 d5 d4 Nf6",
                "comment": "Po d4 białych przechodzisz do gambitu hetmańskiego odrzuconego.",
            },
        ],
    },
]
