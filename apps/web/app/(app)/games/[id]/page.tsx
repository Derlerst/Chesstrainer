"use client";

import clsx from "clsx";
import { Chess } from "chess.js";
import { ChevronFirst, ChevronLast, ChevronLeft, ChevronRight, ExternalLink, FlipVertical, RotateCcw } from "lucide-react";
import Link from "next/link";
import { use, useCallback, useEffect, useMemo, useState } from "react";

import { Board } from "@/components/board/Board";
import { EvalChart } from "@/components/board/EvalChart";
import { Badge, Button, Card, CardHeader, Spinner } from "@/components/ui";
import { api, type GameDetail, type MoveEval } from "@/lib/api";
import { fenAfter, formatLine, pvToSan, START_FEN } from "@/lib/chess";
import {
  CLASS_LABEL,
  CLASS_SYMBOL,
  fmtDateTime,
  fmtEval,
  PHASE,
  PLATFORM,
  RESULT_LABEL,
  TAG_LABEL,
  TIME_CLASS,
  winWhite,
} from "@/lib/labels";

type VarMove = { san: string; uci: string; fen: string };
type Variation = { from: number; moves: VarMove[] };

const BAD = new Set(["inaccuracy", "mistake", "blunder"]);

export default function GamePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [game, setGame] = useState<GameDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cursor, setCursor] = useState(0);
  const [variation, setVariation] = useState<Variation | null>(null);
  const [varIndex, setVarIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [tab, setTab] = useState<"report" | "move">("report");

  const load = useCallback(() => api<GameDetail>(`/api/games/${id}`).then(setGame).catch((e) => setError(e.message)), [id]);
  useEffect(() => {
    load();
  }, [load]);

  const pending = game && game.analysis_status !== "done";
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [pending, load]);

  // Pozycje linii głównej: fens[k] = pozycja po k półruchach.
  const fens = useMemo(() => {
    if (!game) return [START_FEN];
    const list = game.moves.map((m) => m.fen_before);
    const last = game.moves.at(-1);
    if (last) list.push(fenAfter(last.fen_before, last.uci));
    else list.push(game.initial_fen ?? START_FEN);
    return list;
  }, [game]);

  const evalByPly = useMemo(() => new Map((game?.evals ?? []).map((e) => [e.ply, e])), [game]);
  const total = game?.moves.length ?? 0;
  const inVariation = variation !== null && varIndex > 0;
  const fen = inVariation ? variation!.moves[varIndex - 1].fen : fens[cursor] ?? START_FEN;

  const go = useCallback(
    (k: number) => {
      setVariation(null);
      setVarIndex(0);
      setCursor(Math.max(0, Math.min(total, k)));
    },
    [total],
  );

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.target as HTMLElement)?.tagName === "INPUT" || (e.target as HTMLElement)?.tagName === "TEXTAREA") return;
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        if (inVariation) setVarIndex((v) => v - 1);
        else go(cursor - 1);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        if (variation && varIndex < variation.moves.length) setVarIndex((v) => v + 1);
        else if (!inVariation) go(cursor + 1);
      } else if (e.key === "Home") go(0);
      else if (e.key === "End") go(total);
      else if (e.key === "Escape") go(variation ? variation.from : cursor);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [cursor, go, inVariation, total, varIndex, variation]);

  function onBoardMove(from: string, to: string, promotion?: string) {
    const uci = from + to + (promotion ?? "");
    const chess = new Chess(fen);
    let san: string;
    try {
      san = chess.move({ from, to, promotion }).san;
    } catch {
      return;
    }
    if (!inVariation && game && cursor < total && game.moves[cursor].uci === uci) {
      go(cursor + 1);
      return;
    }
    const base: Variation = variation && inVariation ? variation : { from: cursor, moves: [] };
    const moves = [...base.moves.slice(0, inVariation ? varIndex : 0), { san, uci, fen: chess.fen() }];
    setVariation({ from: base.from, moves });
    setVarIndex(moves.length);
    setTab("move");
  }

  // Ruch prowadzący do bieżącej pozycji (linia główna).
  const currentEval: MoveEval | undefined = !inVariation && cursor > 0 ? evalByPly.get(cursor) : undefined;
  // Strzałki silnika tylko na żądanie: najpierw własna próba, potem rozwiązanie.
  const [showBest, setShowBest] = useState(false);
  const shownArrows = useMemo(() => {
    const out: { from: string; to: string; brush: "green" | "red" | "blue" | "yellow" }[] = [];
    if (!showBest || inVariation || !game) return out;
    const ev = evalByPly.get(cursor + 1);
    if (ev?.best_uci) out.push({ from: ev.best_uci.slice(0, 2), to: ev.best_uci.slice(2, 4), brush: "green" });
    const played = game.moves[cursor]?.uci;
    if (ev && played && BAD.has(ev.classification))
      out.push({ from: played.slice(0, 2), to: played.slice(2, 4), brush: "red" });
    return out;
  }, [showBest, inVariation, game, evalByPly, cursor]);

  useEffect(() => setShowBest(false), [cursor]);

  const lastMove = useMemo((): [string, string] | null => {
    if (inVariation) {
      const m = variation!.moves[varIndex - 1];
      return [m.uci.slice(0, 2), m.uci.slice(2, 4)];
    }
    if (!game || cursor === 0) return null;
    const m = game.moves[cursor - 1];
    return [m.uci.slice(0, 2), m.uci.slice(2, 4)];
  }, [inVariation, variation, varIndex, game, cursor]);

  const chartData = useMemo(() => {
    if (!game) return [];
    const first = evalByPly.get(1);
    const pts = [{ ply: 0, win: first ? winWhite(first.cp_before, first.mate_before) : 50, label: "Start" }];
    for (const m of game.moves) {
      const e = evalByPly.get(m.ply);
      if (!e) break;
      pts.push({
        ply: m.ply,
        win: winWhite(e.cp_after, e.mate_after),
        label: `${Math.ceil(m.ply / 2)}${m.ply % 2 ? "." : "…"} ${m.san}  ${fmtEval(e.cp_after, e.mate_after)}`,
      });
    }
    return pts;
  }, [game, evalByPly]);

  if (error) return <p className="text-bad">{error}</p>;
  if (!game) return <Spinner />;

  const orientation: "white" | "black" = (game.user_color === "black") !== flipped ? "black" : "white";
  const barWin = currentEval ? winWhite(currentEval.cp_after, currentEval.mate_after) : chartData[0]?.win ?? 50;
  const userColor = game.user_color;
  const report = game.report;
  const top = orientation === "white" ? game.black : game.white;
  const bottom = orientation === "white" ? game.white : game.black;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <Link href="/games" className="text-sm text-muted hover:text-fg">
          ← Moje partie
        </Link>
        <h1 className="text-lg font-semibold">
          {game.white.name} – {game.black.name}
        </h1>
        <Badge>{PLATFORM[game.source]}</Badge>
        {game.time_class && <Badge>{TIME_CLASS[game.time_class] ?? game.time_class} {game.time_control}</Badge>}
        <span className="text-sm text-muted">{fmtDateTime(game.played_at)}</span>
        {game.user_result && (
          <span className={clsx("text-sm font-medium", game.user_result === "win" ? "text-good" : game.user_result === "loss" ? "text-bad" : "text-muted")}>
            {RESULT_LABEL[game.user_result]} ({game.result})
          </span>
        )}
        {game.url && (
          <a href={game.url} target="_blank" rel="noreferrer" className="ml-auto inline-flex items-center gap-1 text-xs text-muted hover:text-fg">
            Otwórz na platformie <ExternalLink className="h-3 w-3" />
          </a>
        )}
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,560px)_1fr]">
        {/* Szachownica */}
        <div className="space-y-2">
          <PlayerLine name={top.name} rating={top.rating} />
          <div className="flex gap-2">
            <div className="relative w-3 shrink-0 overflow-hidden rounded bg-[#2b2b2b]" title="Ocena pozycji (szansa wygranej)">
              <div
                className="absolute inset-x-0 bg-[#e8e8e8] transition-all duration-300"
                style={orientation === "white" ? { bottom: 0, height: `${barWin}%` } : { top: 0, height: `${barWin}%` }}
              />
            </div>
            <div className="min-w-0 flex-1">
              <Board fen={fen} orientation={orientation} lastMove={lastMove} arrows={shownArrows} onMove={onBoardMove} />
            </div>
          </div>
          <PlayerLine name={bottom.name} rating={bottom.rating} />
          <div className="flex items-center justify-center gap-1">
            <Button size="sm" variant="ghost" onClick={() => go(0)} aria-label="Początek"><ChevronFirst className="h-4 w-4" /></Button>
            <Button size="sm" variant="ghost" onClick={() => (inVariation ? setVarIndex(varIndex - 1) : go(cursor - 1))} aria-label="Wstecz"><ChevronLeft className="h-4 w-4" /></Button>
            <Button size="sm" variant="ghost" onClick={() => (variation && varIndex < variation.moves.length ? setVarIndex(varIndex + 1) : !inVariation && go(cursor + 1))} aria-label="Dalej"><ChevronRight className="h-4 w-4" /></Button>
            <Button size="sm" variant="ghost" onClick={() => go(total)} aria-label="Koniec"><ChevronLast className="h-4 w-4" /></Button>
            <Button size="sm" variant="ghost" onClick={() => setFlipped((f) => !f)} aria-label="Obróć"><FlipVertical className="h-4 w-4" /></Button>
            {game.analysis_status === "done" && !inVariation && cursor < total && (
              <Button size="sm" variant="secondary" onClick={() => setShowBest((s) => !s)}>
                {showBest ? "Ukryj ruch silnika" : "Pokaż ruch silnika"}
              </Button>
            )}
          </div>
          {variation && (
            <Card className="flex flex-wrap items-center gap-2 p-3 text-sm">
              <span className="text-xs text-muted">Twój wariant:</span>
              <span className="font-mono text-xs">{formatLine(fens[variation.from], variation.moves.map((m) => m.san))}</span>
              <Button size="sm" variant="ghost" className="ml-auto" onClick={() => go(variation.from)}>
                <RotateCcw className="h-3.5 w-3.5" /> Wróć do partii
              </Button>
            </Card>
          )}
          {chartData.length > 1 && (
            <Card className="px-2 pt-2">
              <EvalChart data={chartData} cursor={inVariation ? variation!.from : cursor} onSelect={go} />
            </Card>
          )}
        </div>

        {/* Panel boczny */}
        <div className="space-y-4">
          {pending && <AnalysisPending status={game.analysis_status} id={game.id} onQueued={load} />}

          <Card>
            <div className="flex border-b border-border text-sm">
              {(["report", "move"] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className={clsx("px-4 py-2.5", tab === t ? "border-b-2 border-accent text-fg" : "text-muted hover:text-fg")}
                >
                  {t === "report" ? "Raport partii" : "Ruch"}
                </button>
              ))}
            </div>
            {tab === "report" ? (
              report ? (
                <ReportPanel game={game} onJump={(ply) => { go(ply - 1); setTab("move"); }} />
              ) : (
                <p className="p-5 text-sm text-muted">Raport pojawi się po analizie Stockfisha.</p>
              )
            ) : (
              <MovePanel game={game} cursor={cursor} ev={currentEval} inVariation={inVariation} fens={fens} />
            )}
          </Card>

          <Card>
            <CardHeader title="Notacja" subtitle="← → nawigacja, kliknij ruch, wykonaj własny ruch na szachownicy" />
            <MoveList game={game} evalByPly={evalByPly} cursor={inVariation ? -1 : cursor} onSelect={go} userColor={userColor} />
          </Card>
        </div>
      </div>
    </div>
  );
}

function PlayerLine({ name, rating }: { name: string | null; rating: number | null }) {
  return (
    <div className="flex items-center gap-2 pl-5 text-sm">
      <span className="font-medium">{name ?? "?"}</span>
      {rating && <span className="text-muted tabular-nums">({rating})</span>}
    </div>
  );
}

function AnalysisPending({ status, id, onQueued }: { status: string | null; id: string; onQueued: () => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <Card className="flex items-center gap-3 p-4 text-sm">
      <Spinner />
      <div className="flex-1">
        {status === "running" ? "Stockfish analizuje tę partię…" : status === "failed" ? "Analiza się nie powiodła." : "Partia czeka w kolejce analiz."}
      </div>
      {status !== "running" && (
        <Button
          size="sm"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            await api(`/api/games/${id}/analyze`, { method: "POST" });
            onQueued();
            setBusy(false);
          }}
        >
          Analizuj teraz
        </Button>
      )}
    </Card>
  );
}

function MoveList({
  game,
  evalByPly,
  cursor,
  onSelect,
  userColor,
}: {
  game: GameDetail;
  evalByPly: Map<number, MoveEval>;
  cursor: number;
  onSelect: (k: number) => void;
  userColor: string | null;
}) {
  const rows: { no: number; w?: GameDetail["moves"][number]; b?: GameDetail["moves"][number] }[] = [];
  const startsBlack = game.moves[0]?.fen_before.split(" ")[1] === "b";
  game.moves.forEach((m, i) => {
    const isWhite = startsBlack ? i % 2 === 1 : i % 2 === 0;
    const no = Number(m.fen_before.split(" ")[5]);
    if (isWhite || rows.length === 0) rows.push({ no });
    rows[rows.length - 1][isWhite ? "w" : "b"] = m;
  });

  const cell = (m?: GameDetail["moves"][number]) => {
    if (!m) return <span />;
    const e = evalByPly.get(m.ply);
    const mine = userColor && e?.color === userColor;
    return (
      <button
        onClick={() => onSelect(m.ply)}
        className={clsx(
          "flex items-center gap-1 rounded px-1.5 py-0.5 text-left font-mono text-[13px] hover:bg-panel2",
          cursor === m.ply && "bg-accent/20 text-fg",
        )}
      >
        <span className={clsx(!mine && "opacity-80")}>{m.san}</span>
        {e && CLASS_SYMBOL[e.classification] && (
          <span className={`cls-${e.classification} text-[11px] font-semibold`}>{CLASS_SYMBOL[e.classification]}</span>
        )}
      </button>
    );
  };

  return (
    <div className="max-h-80 overflow-y-auto p-2">
      <div className="grid grid-cols-[2.5rem_1fr_1fr] gap-y-0.5 text-sm">
        {rows.map((r) => (
          <div key={r.no} className="contents">
            <span className="py-0.5 text-right pr-2 text-muted tabular-nums">{r.no}.</span>
            {cell(r.w)}
            {cell(r.b)}
          </div>
        ))}
      </div>
    </div>
  );
}

function MovePanel({
  game,
  cursor,
  ev,
  inVariation,
  fens,
}: {
  game: GameDetail;
  cursor: number;
  ev?: MoveEval;
  inVariation: boolean;
  fens: string[];
}) {
  if (inVariation) {
    return (
      <p className="p-5 text-sm text-muted">
        Analizujesz własny wariant. Ocena silnika dla wariantów pojawi się w etapie 2 (analiza w przeglądarce). Wróć do partii klawiszem Esc.
      </p>
    );
  }
  if (cursor === 0) return <p className="p-5 text-sm text-muted">Pozycja początkowa. Przejdź do ruchu, aby zobaczyć jego ocenę.</p>;
  const move = game.moves[cursor - 1];
  if (!ev) return <p className="p-5 text-sm text-muted">Brak analizy dla tego ruchu.</p>;
  const fenBefore = fens[cursor - 1];
  const bestLine = pvToSan(fenBefore, ev.best_pv, 8);
  const refutation = pvToSan(fens[cursor], ev.played_pv, 8);
  const isBad = BAD.has(ev.classification);
  return (
    <div className="space-y-4 p-5 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-base">
          {Math.ceil(move.ply / 2)}
          {move.ply % 2 ? "." : "…"} {move.san}
        </span>
        <span className={`cls-${ev.classification} font-semibold`}>{CLASS_LABEL[ev.classification]}</span>
        <Badge>{PHASE[ev.phase]}</Badge>
        {ev.tags.map((t) => (
          <Badge key={t} className="border-warn/40 text-warn">
            {TAG_LABEL[t] ?? t}
          </Badge>
        ))}
      </div>
      <div className="grid grid-cols-3 gap-3 text-xs">
        <Metric label="Szansa przed" value={`${ev.win_before.toFixed(0)}%`} />
        <Metric label="Szansa po" value={`${ev.win_after.toFixed(0)}%`} />
        <Metric label="Strata" value={`${ev.win_loss.toFixed(1)} pkt`} tone={isBad ? "bad" : undefined} />
      </div>
      <div className="text-xs text-muted">
        Ocena silnika po ruchu: <span className="font-mono text-fg">{fmtEval(ev.cp_after, ev.mate_after)}</span>
      </div>
      {ev.best_san && ev.best_uci !== move.uci && (
        <div>
          <div className="text-xs text-muted">Najlepszy ruch według Stockfisha</div>
          <div className="mt-1 font-mono">{formatLine(fenBefore, bestLine)}</div>
        </div>
      )}
      {isBad && refutation.length > 0 && (
        <div>
          <div className="text-xs text-muted">Konsekwencje Twojego ruchu (odpowiedź silnika)</div>
          <div className="mt-1 font-mono">{formatLine(fens[cursor], refutation)}</div>
        </div>
      )}
      {ev.alt_lines && ev.alt_lines.length > 1 && (
        <div>
          <div className="text-xs text-muted">Najlepsze warianty (MultiPV)</div>
          <ul className="mt-1 space-y-1">
            {ev.alt_lines.map((l, i) => (
              <li key={i} className="font-mono text-xs">
                <span className="mr-2 inline-block w-12 text-muted">{fmtEval(l.cp, l.mate)}</span>
                {formatLine(fenBefore, pvToSan(fenBefore, l.pv, 6))}
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-xs text-muted">
        Wyjaśnienia słowne i lekcje do zapamiętania doda trener AI w etapie 2, na podstawie tych danych z silnika.
      </p>
    </div>
  );
}

function Metric({ label, value, tone }: { label: string; value: string; tone?: "bad" }) {
  return (
    <div className="rounded-lg border border-border bg-bg p-2.5">
      <div className="text-muted">{label}</div>
      <div className={clsx("mt-0.5 text-base font-semibold tabular-nums", tone === "bad" && "text-bad")}>{value}</div>
    </div>
  );
}

function ReportPanel({ game, onJump }: { game: GameDetail; onJump: (ply: number) => void }) {
  const r = game.report!;
  const color = (game.user_color ?? "white") as "white" | "black";
  const opp = color === "white" ? "black" : "white";
  const phases = r.phase_summary[color] ?? {};
  return (
    <div className="space-y-5 p-5 text-sm">
      <div className="grid grid-cols-2 gap-3">
        <Metric label="Twoja dokładność" value={r.accuracy[color] !== null ? `${r.accuracy[color]!.toFixed(1)}%` : "—"} />
        <Metric label="Dokładność przeciwnika" value={r.accuracy[opp] !== null ? `${r.accuracy[opp]!.toFixed(1)}%` : "—"} />
      </div>
      {game.platform_accuracy && game.platform_accuracy[color] !== undefined && (
        <p className="text-xs text-muted">
          Dla porównania: {PLATFORM[game.source]} podaje {Number(game.platform_accuracy[color]).toFixed(1)}%.
        </p>
      )}

      <div>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Fazy gry (Twoje ruchy)</h3>
        <table className="w-full text-xs tabular-nums">
          <thead className="text-left text-muted">
            <tr>
              <th className="py-1 font-normal">Faza</th>
              <th className="font-normal">Ruchy</th>
              <th className="font-normal">Dokładność</th>
              <th className="font-normal cls-inaccuracy">?!</th>
              <th className="font-normal cls-mistake">?</th>
              <th className="font-normal cls-blunder">??</th>
            </tr>
          </thead>
          <tbody>
            {(["opening", "middlegame", "endgame"] as const).map((p) =>
              phases[p] ? (
                <tr key={p} className="border-t border-border">
                  <td className="py-1.5">{PHASE[p]}</td>
                  <td>{phases[p].moves}</td>
                  <td>{phases[p].accuracy.toFixed(1)}%</td>
                  <td>{phases[p].inaccuracies}</td>
                  <td>{phases[p].mistakes}</td>
                  <td>{phases[p].blunders}</td>
                </tr>
              ) : null,
            )}
          </tbody>
        </table>
      </div>

      <div>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Najważniejsze błędy</h3>
        {r.key_moments.length === 0 ? (
          <p className="text-xs text-muted">Brak błędów klasy „błąd” lub „poważny błąd” w Twoich ruchach.</p>
        ) : (
          <ul className="space-y-3">
            {r.key_moments.map((k) => (
              <li key={k.ply} className="rounded-lg border border-border bg-bg p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono">
                    {k.move_number}
                    {k.color === "white" ? "." : "…"} {k.played}
                  </span>
                  <span className={`cls-${k.classification} text-xs font-semibold`}>{CLASS_LABEL[k.classification]}</span>
                  <span className="text-xs text-muted">{PHASE[k.phase]}</span>
                  <span className="text-xs text-muted tabular-nums">
                    {k.win_before.toFixed(0)}% → {k.win_after.toFixed(0)}%
                  </span>
                  <Button size="sm" variant="ghost" className="ml-auto" onClick={() => onJump(k.ply)}>
                    Pokaż pozycję
                  </Button>
                </div>
                {k.tags.length > 0 && (
                  <div className="mt-1 flex flex-wrap gap-1">
                    {k.tags.map((t) => (
                      <Badge key={t} className="border-warn/40 text-warn">{TAG_LABEL[t] ?? t}</Badge>
                    ))}
                  </div>
                )}
                {k.best && (
                  <div className="mt-2 text-xs">
                    <span className="text-muted">Lepiej: </span>
                    <span className="font-mono">{formatLine(k.fen, k.best_line)}</span>
                  </div>
                )}
                {k.refutation.length > 0 && (
                  <div className="mt-1 text-xs">
                    <span className="text-muted">Po Twoim ruchu: </span>
                    <span className="font-mono">{formatLine(fenAfter(k.fen, sanToUci(k.fen, k.played)), k.refutation)}</span>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
      <p className="text-xs text-muted">Silnik: {r.engine_version}. Podpowiedź: zanim klikniesz „Pokaż ruch silnika”, spróbuj sam znaleźć lepszy ruch.</p>
    </div>
  );
}

function sanToUci(fen: string, san: string): string {
  const m = new Chess(fen).move(san);
  return m.from + m.to + (m.promotion ?? "");
}
