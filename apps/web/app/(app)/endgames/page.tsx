"use client";

import clsx from "clsx";
import { Chess } from "chess.js";
import { ArrowLeft, CheckCircle2, Lightbulb, RotateCcw, XCircle } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Board } from "@/components/board/Board";
import { Fig } from "@/components/coach/CoachText";
import { Badge, Button, Card, CardHeader, Spinner } from "@/components/ui";
import { api, type EndgameCourse, type EndgameExercise, type EndgameMove } from "@/lib/api";

const GOAL_LABEL: Record<string, string> = {
  mate: "Zamatuj",
  promote: "Przeprowadź piona",
  draw: "Utrzymaj remis",
};

type Detail = Pick<EndgameExercise, "key" | "title" | "fen" | "goal" | "max_moves" | "color"> & { hint: string; level: number };

function Player({ ex, onBack, onDone }: { ex: Detail; onBack: () => void; onDone: () => void }) {
  const [fen, setFen] = useState(ex.fen);
  const [movesMade, setMovesMade] = useState(0);
  const [history, setHistory] = useState<string[]>([]);
  const [last, setLast] = useState<[string, string] | null>(null);
  const [busy, setBusy] = useState(false);
  const [hintsUsed, setHintsUsed] = useState(0);
  const [showHint, setShowHint] = useState(false);
  const [engineHint, setEngineHint] = useState<string | null>(null);
  const [end, setEnd] = useState<EndgameMove | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [boardKey, setBoardKey] = useState(0);
  const started = useRef(Date.now());

  async function onMove(from: string, to: string, promotion?: string) {
    const uci = from + to + (promotion ?? "");
    const chess = new Chess(fen);
    const isPromo = chess.moves({ verbose: true }).some((m) => m.from === from && m.to === to && m.promotion);
    const move = isPromo && !promotion ? uci + "q" : uci;
    setBusy(true);
    setError(null);
    setEngineHint(null);
    try {
      const r = await api<EndgameMove>(`/api/endgames/${ex.key}/move`, {
        method: "POST",
        body: JSON.stringify({ fen, uci: move, moves_made: movesMade }),
      });
      setMovesMade(r.moves_made);
      setHistory((h) => [...h, r.user_san, ...(r.reply ? [r.reply.san] : [])]);
      setFen(r.fen);
      setLast(r.reply ? [r.reply.uci.slice(0, 2), r.reply.uci.slice(2, 4)] : [from, to]);
      if (r.status !== "continue") {
        setEnd(r);
        await api(`/api/endgames/${ex.key}/result`, {
          method: "POST",
          body: JSON.stringify({
            success: r.status === "success",
            moves: r.moves_made,
            hints_used: hintsUsed,
            time_ms: Date.now() - started.current,
          }),
        }).catch(() => undefined);
        onDone();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Błąd");
    } finally {
      setBusy(false);
      setBoardKey((k) => k + 1);
    }
  }

  async function askEngine() {
    setHintsUsed((n) => n + 1);
    const r = await api<{ move: string | null }>(`/api/endgames/${ex.key}/hint`, {
      method: "POST",
      body: JSON.stringify({ fen }),
    });
    setEngineHint(r.move);
  }

  function hintIdea() {
    if (!showHint) setHintsUsed((n) => n + 1);
    setShowHint(true);
  }

  function restart() {
    setFen(ex.fen);
    setMovesMade(0);
    setHistory([]);
    setLast(null);
    setHintsUsed(0);
    setShowHint(false);
    setEngineHint(null);
    setEnd(null);
    setError(null);
    started.current = Date.now();
    setBoardKey((k) => k + 1);
  }

  const startWhite = ex.color === "white";
  return (
    <div className="space-y-4">
      <button onClick={onBack} className="flex items-center gap-1.5 text-sm text-muted hover:text-fg">
        <ArrowLeft className="h-4 w-4" /> Wszystkie poziomy
      </button>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,520px)_1fr]">
        <Board
          key={boardKey}
          fen={fen}
          orientation={ex.color}
          lastMove={last}
          interactive={!busy && !end}
          onMove={onMove}
        />
        <Card>
          <CardHeader
            title={ex.title}
            subtitle={`Poziom ${ex.level} · grasz ${startWhite ? "białymi" : "czarnymi"} przeciw Stockfishowi`}
            action={<Badge>{GOAL_LABEL[ex.goal]}</Badge>}
          />
          <div className="space-y-4 p-5 text-sm">
            <p>
              Cel: <b>{GOAL_LABEL[ex.goal].toLowerCase()}</b>
              {ex.goal === "draw" ? ` przez ${ex.max_moves} ruchów.` : ` w maksymalnie ${ex.max_moves} ruchach.`}{" "}
              Silnik sprawdza każdy Twój ruch: jeśli wypuścisz {ex.goal === "draw" ? "remis" : "wygraną"}, próba się kończy.
            </p>
            <div className="flex items-center gap-4 text-xs text-muted">
              <span>
                Ruch {movesMade}/{ex.max_moves}
              </span>
              <span>Podpowiedzi: {hintsUsed}</span>
              {busy && <span>Stockfish myśli…</span>}
            </div>
            {history.length > 0 && (
              <div className="flex flex-wrap gap-x-2 gap-y-1 leading-7">
                {history.map((san, i) => {
                  const ply = startWhite ? i : i + 1;
                  return (
                    <span key={i}>
                      {ply % 2 === 0 && <span className="text-muted">{ply / 2 + 1}.</span>}
                      {i === 0 && ply % 2 === 1 && <span className="text-muted">1…</span>} <Fig san={san} />
                    </span>
                  );
                })}
              </div>
            )}
            {error && <p className="text-bad">{error}</p>}
            {!end && (
              <div className="space-y-2 border-t border-border pt-4">
                {showHint ? (
                  <p className="rounded-lg border border-accent/40 bg-accent/5 p-3">{ex.hint}</p>
                ) : (
                  <Button size="sm" onClick={hintIdea}>
                    <Lightbulb className="h-4 w-4" /> Podpowiedź (idea)
                  </Button>
                )}
                {showHint &&
                  (engineHint ? (
                    <p className="text-xs">
                      Stockfish gra tu <Fig san={engineHint} />. Zanim zagrasz, odpowiedz sobie: dlaczego ten ruch?
                    </p>
                  ) : (
                    <Button size="sm" variant="ghost" onClick={askEngine}>
                      Nadal nie wiem, pokaż ruch silnika
                    </Button>
                  ))}
              </div>
            )}
            {end && (
              <div className="space-y-3 border-t border-border pt-4">
                <div className="flex items-center gap-2 font-medium">
                  {end.status === "success" ? (
                    <CheckCircle2 className="h-5 w-5 text-good" />
                  ) : (
                    <XCircle className="h-5 w-5 text-bad" />
                  )}
                  {end.message}
                </div>
                {end.best_was && (
                  <p>
                    Najlepszy ruch w tamtej pozycji według Stockfisha: <Fig san={end.best_was} />
                  </p>
                )}
                {end.lesson && <p className="rounded-lg border border-border bg-panel2 p-3">{end.lesson}</p>}
                <Button onClick={restart}>
                  <RotateCcw className="h-4 w-4" /> Jeszcze raz
                </Button>
              </div>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}

export default function EndgamesPage() {
  const [course, setCourse] = useState<EndgameCourse | null>(null);
  const [active, setActive] = useState<Detail | null>(null);

  const load = useCallback(() => api<EndgameCourse>("/api/endgames").then(setCourse), []);
  useEffect(() => {
    load().catch(() => undefined);
  }, [load]);

  async function open(key: string) {
    setActive(await api<Detail>(`/api/endgames/${key}`));
  }

  if (active)
    return (
      <Player
        key={active.key}
        ex={active}
        onBack={() => setActive(null)}
        onDone={() => load().catch(() => undefined)}
      />
    );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Końcówki</h1>
        <p className="mt-1 text-sm text-muted">
          Osiem poziomów. Każdą pozycję rozgrywasz przeciw Stockfishowi, a silnik pilnuje, czy nie wypuszczasz wygranej.
        </p>
      </div>
      {!course ? (
        <Spinner />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {course.levels.map((lv) => (
            <Card key={lv.level}>
              <CardHeader
                title={`${lv.level}. ${lv.title}`}
                subtitle={lv.focus}
                action={
                  <span className={clsx("text-xs", lv.done === lv.total ? "text-good" : "text-muted")}>
                    {lv.done}/{lv.total}
                  </span>
                }
              />
              <div className="divide-y divide-border border-t border-border">
                {lv.exercises.map((e) => (
                  <button
                    key={e.key}
                    onClick={() => open(e.key)}
                    className="flex w-full items-center gap-3 px-5 py-3 text-left text-sm hover:bg-panel2"
                  >
                    {e.successes > 0 ? (
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-good" />
                    ) : (
                      <span className="h-4 w-4 shrink-0 rounded-full border border-border" />
                    )}
                    <span className="flex-1">{e.title}</span>
                    {e.due && <Badge className="border-warn/40 text-warn">powtórka</Badge>}
                    <span className="text-xs text-muted">
                      {GOAL_LABEL[e.goal]}
                      {e.attempts > 0 && ` · ${e.successes}/${e.attempts}`}
                    </span>
                  </button>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
