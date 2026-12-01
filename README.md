# Chesstrainer

Personal Chess Coach AI: osobisty trener szachowy, który pobiera Twoje partie z Chess.com i Lichess, analizuje je Stockfishem i pokazuje, gdzie naprawdę tracisz punkty. Cel: od ~700 do 1800 Elo.

Dokument projektowy (architektura, schemat bazy, limity API, plan etapów): [Personal Chess Coach AI — dokument projektowy MVP](https://claude.ai/artifact/Wz3YvaDZ8ognYPg5Pos4Sq).

## Co działa (Etap 1 — MVP)

- **Konto użytkownika**: przy pierwszym uruchomieniu zakładasz konto (e-mail + hasło, Argon2id, sesja w cookie httpOnly). Potem rejestracja się zamyka.
- **Synchronizacja Chess.com i Lichess**: pierwsza pełna historia, potem tylko nowe partie (ETag dla Chess.com, `since` dla Lichess). Auto-sync co 6 h (Chess.com) i co 1 h (Lichess), przycisk „Synchronizuj”, historia i błędy synchronizacji. Zapytania jedno po drugim, obsługa HTTP 429 / 404 / 410.
- **Import PGN**: wiele plików naraz lub wklejony tekst, walidacja, raport błędnych partii, deduplikacja także między platformą a plikiem.
- **Analiza Stockfishem w tle**: dwa przebiegi (cała partia + głębiej z MultiPV 3 w momentach krytycznych), klasyfikacja Best / Excellent / Good / Inaccuracy / Mistake / Blunder po spadku szansy wygranej, z regułami kontekstu (pozycja rozstrzygnięta, przegapiony mat, przegapiona wygrana, ruch trudny do znalezienia, pozostawiona figura, niedoczas). Cache ewaluacji pozycji.
- **Raport partii**: dokładność, błędy według faz (debiut / gra środkowa / końcówka), 3 najważniejsze błędy z najlepszym wariantem i konsekwencjami.
- **Szachownica**: odtwarzanie, klawisze ← →, klik w notację, wykres oceny, własne warianty, strzałki silnika dopiero na żądanie (najpierw własna próba).
- **Dashboard**: ranking per platforma i tempo z linią celu 1800, wyniki białymi / czarnymi i per tempo, jakość gry w czasie, błędy według fazy, powtarzające się problemy.

## Etap 2 — inteligentny trener

- **Trening myślenia** (`/training`): pozycje z Twoich błędów i poważnych błędów. Najpierw piszesz, co grozi przeciwnik, zagrywasz 2–5 kandydatów na szachownicy, wybierasz ruch i opisujesz plan. Stockfish sprawdza ruch (zaliczony, jeśli traci najwyżej 5 pkt szansy wygranej względem najlepszego). Przy złym ruchu widzisz odpowiedź przeciwnika i próbujesz dalej. Dwie podpowiedzi (schemat myślenia z faktami silnika, potem która figura), na końcu rozwiązanie z wariantami.
- **Powtórki SM-2 i dobór zadań**: najpierw pozycje do powtórki, potem nowe, ważone motywami, które najczęściej pojawiają się w Twoich błędach, i dopasowane do poziomu (1–5) liczonego z ostatnich prób. Zapisywany jest czas, liczba prób, podpowiedzi i rodzaj błędu.
- **Motywy**: mat, widełki, związanie, odsłona, podwójny atak, ofiara, wisząca figura, obrona, końcówka, decyzja pozycyjna (heurystyki na python-chess).
- **Trener AI (Claude)**: wyjaśnienie błędu w analizie partii, komentarz do Twojego procesu myślenia po każdej próbie, diagnoza na stronie „Mój trener AI” (3 najważniejsze błędy, schematy, największa słabość, weryfikacja samooceny z profilu, podział czasu treningu).
- **Ugruntowanie**: Claude dostaje tylko fakty z silnika (FEN, warianty SAN, szanse wygranej, motywy, szachy/bicia). Każdy ruch w odpowiedzi musi być w znaczniku `[[SAN]]` i występować w danych. Odpowiedź z innym ruchem jest odrzucana (jedna poprawka, potem błąd zamiast zmyślonego wariantu).

### Klucz Anthropic

Dopisz do `.env` na serwerze `ANTHROPIC_API_KEY=...` (klucz z console.anthropic.com → API Keys) i zrestartuj api: `docker compose up -d api`. Klucz jest tylko po stronie serwera. Bez klucza wszystko poza tekstami trenera działa normalnie. Model i staranność: `COACH_MODEL` (domyślnie `claude-opus-5-5`), `COACH_EFFORT` (`low` / `medium` / `high`).

Moduły Etapu 3–4 (debiuty, gra środkowa, końcówki, plan treningowy) są widoczne w menu jako „etap N”.

## Etap 3 — system edukacyjny

- **Debiuty** (`/openings`): repertuar białymi (włoska, 1.e4 e5 bez 2.Nf3 Nc6, Alapin, francuska wymienna, Caro-Kann z przodu, skandynawska, Pirc) i czarnymi (Caro-Kann, QGD, systemy przeciw 1.d4/1.c4/1.Nf3). Każdy debiut: idee, plany, struktury, typowe błędy, przejście do gry środkowej. Każdy ruch repertuaru sprawdzony Stockfishem (strata maks. 30 cp). Linie trzymane w bazie per użytkownik (`repertoire_lines`) z powtórkami SM-2.
- **Ćwiczenie linii**: przeciwnik gra sam, Ty grasz swoje ruchy; drugi błąd w tym samym miejscu pokazuje ruch z repertuaru.
- **Twoje partie vs repertuar**: po analizie każdej partii worker sprawdza, gdzie zszedłeś z repertuaru; ta linia wskakuje na początek kolejki z opisem („W partii z X zagrałeś 4. d3, w repertuarze: c3”).
- **Końcówki** (`/endgames`): 8 poziomów, 16 pozycji rozgrywanych przeciw Stockfishowi. Silnik sprawdza każdy ruch: wypuszczenie wygranej (lub remisu w obronie) kończy próbę i pokazuje najlepszy ruch. Lekcja dopiero po próbie.
- **Gra środkowa** (`/middlegame`): 10 zasad z pytaniem kontrolnym + pozycje z Twoich błędów pozycyjnych w grze środkowej.
- **Trening**: filtr Taktyka / Decyzje pozycyjne.
- **Powtórki na dziś** na dashboardzie (`/api/review/today`): pozycje z partii, linie debiutowe, końcówki.

## Etap 4 — długoterminowy rozwój

- **Statystyki i plan** (`/stats`):
  - *Postępy*: tygodniowe błędy i podstawki na 100 ruchów (Stockfish, tylko Twoje ruchy), dokładność, wynik, skuteczność ćwiczeń, czas nauki per obszar.
  - *Powtarzające się błędy*: ostatnie 4 tygodnie vs 8 tygodni wcześniej — obszary, motywy z partii, błędy myślenia z treningu. Trend dopiero od 80 ruchów w każdym oknie (mniej to szum).
  - *Plan tygodnia*: liczba godzin do ustawienia (domyślnie 8). 20% czasu stale na partie rapid i ich analizę, reszta według tego, gdzie tracisz punkty w partiach i jak idą ćwiczenia. Konkretne zadania i postęp w tygodniu.
  - *Plan 12 miesięcy*: punkt kontrolny 30 kwietnia — kryteria mierzalne (podstawki o połowę, taktyka ≥ 70% na poziomie 3+, końcówki 1–4, 80% głównych linii) + orientacyjny ranking liniowo do celu, osobno dla platformy i tempa.
  - *Raporty tygodniowe*: worker tworzy raport za zakończony tydzień i nowy plan (co godzinę sprawdza, czy czegoś brakuje). Komentarz trenera (Claude) opcjonalnie, na żądanie — bez ruchów, tylko z liczb raportu.
- **Adaptacja trudności**: poziom taktyki (jak w Etapie 2), poziom końcówek = pierwszy nieukończony, nowe linie debiutowe dziennie 1–3 zależnie od skuteczności ostatnich 20 powtórek.
- **Dziennik nauki** (`activity_log`): każde ukończone zadanie, linia i końcówka; pojedyncze zadanie liczy się maks. 15 min. Migracja przenosi dotychczasowe próby z treningu.
- **Docker**: worker i web czekają, aż API skończy migracje (healthcheck na `/api/health`).

## Uruchomienie lokalne (Docker)

Wymagania: Docker z Compose v2.24+.

```bash
cp .env.example .env
# ustaw POSTGRES_PASSWORD i HTTP_USER_AGENT (z Twoim e-mailem kontaktowym) w .env
docker compose up -d --build
```

Otwórz http://localhost:3000, załóż konto, a w **Ustawienia i integracje** dodaj konta Chess.com i Lichess. Pierwsza synchronizacja ruszy automatycznie, a worker zacznie analizować partie od najnowszych.

Analiza jednej partii przy domyślnych ustawieniach (1 mln węzłów na pozycję, 3 wątki) trwa ok. 30–60 s. Pełna historia kilkuset partii liczy się więc kilka godzin w tle. Żeby przyspieszyć start, zmniejsz `ENGINE_NODES_PASS1` w `.env`.

## Uruchomienie na VPS

1. Serwer z Dockerem (np. 4 vCPU / 8 GB), rekord DNS A domeny wskazujący na serwer.
2. W `.env`: `DOMAIN=twoja-domena.pl`, `COOKIE_SECURE=true`, silne `POSTGRES_PASSWORD`.
3. Start z HTTPS (Caddy) i codzienną kopią bazy do `./backups` (retencja 30 dni):

```bash
docker compose -f docker-compose.yml -f infra/docker-compose.prod.yml up -d --build
```

Kopie z `./backups` warto dodatkowo wysyłać poza serwer (np. `rclone` do Backblaze B2).

## Rozwój bez Dockera

```bash
# backend
cd apps/api
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
export DATABASE_URL=postgresql+psycopg://chess:chess@localhost:5432/chess_coach
alembic upgrade head
uvicorn app.main:app --reload          # API na :8000
python -m app.worker.main              # worker (wymaga stockfish w PATH lub STOCKFISH_PATH)

# testy (osobna baza chess_test)
DATABASE_URL=postgresql+psycopg://chess:chess@localhost:5432/chess_test pytest

# frontend
cd apps/web
npm install
API_URL=http://localhost:8000 npm run dev   # :3000
```

## Struktura

```
apps/api      FastAPI, SQLAlchemy, Alembic, worker (kolejka w Postgres), integracje, Stockfish
apps/web      Next.js 15 + TypeScript, Tailwind, chessground, Recharts
infra         Caddy (HTTPS), skrypt kopii zapasowych, compose produkcyjny
```

## Klucze i sekrety

Chess.com i Lichess udostępniają partie publicznie, bez kluczy. Jedyny zewnętrzny klucz to `ANTHROPIC_API_KEY` (trener AI). Wszystkie sekrety (hasło bazy, klucz Anthropic) są tylko w `.env` po stronie serwera, nigdy w kodzie frontendu.
