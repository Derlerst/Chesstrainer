"use client";

import clsx from "clsx";
import { Chess } from "chess.js";
import { ChevronLeft, ChevronRight, Eye, Lightbulb, MessageSquareText, Play, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { Board } from "@/components/board/Board";
import { CoachText, Fig, SanLine } from "@/components/coach/CoachText";
import { Badge, Button, Card, CardHeader, Empty, Select, Spinner } from "@/components/ui";
import {
  api,
  ApiError,
  type CompleteResult,
  type Feedback,
  type MoveCheck,
  type TrainingNext,
  type TrainingStats,
} from "@/lib/api";
import { ERROR_TYPE_LABEL, fmtDate, PHASE, THEME_LABEL, TIME_CLASS } from "@/lib/labels";

type Candidate = { uci: string; san: string };

const EVALUATIONS = ["", "Wygrywam", "Jestem lepszy", "Równo", "Jestem gorszy", "Przegrywam"];

const CHECKLIST = [
  "Co grozi przeciwnik?",
  "Czy mój król jest bezpieczny?",
  "Czy są szachy, bicia, groźby?",
  "Jakie mam ruchy kandydatów?",
  "Jak przeciwnik odpowie na każdy z nich?",
  "Który wariant jest najlepszy?",
  "Czy po ruchu nic nie zostawiam bez obrony?",
];

export default function TrainingPage() {
  const [data, setData] = useState<TrainingNext | null>(null);
  const [stats, setStats] = useState<TrainingStats | null>(null);
  const [theme, setTheme] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (t: string) => {
    setLoading(true);
    const [next, st] = await Promise.all([
      api<TrainingNext>(`/api/training/next${t ? `?theme=${t}` : ""}`),
      api<TrainingStats>("/api/training/stats"),
    ]);
    setData(next);
    setStats(st);
    setLoading(false);
  }, []);

  useEffect(() => {
    load(theme).catch(() => setLoading(false));
  }, [load, theme]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Trening myślenia</h1>
          <p className="mt-1 text-sm text-muted">
            Pozycje z Twoich własnych błędów. Najpierw myślisz sam, potem podpowiedź, na końcu rozwiązanie.
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs text-muted">
          {stats && (
            <>
              <span>
                Do powtórki: <b className="text-fg">{stats.due}</b>
              </span>
              <span>
                Nowe: <b className="text-fg">{stats.new}</b>
              </span>
              <span>
                Poziom: <b className="text-fg">{stats.level}/5</b>
              </span>
            </>
          )}
          <Select value={theme} onChange={(e) => setTheme(e.target.value)} aria-label="Motyw">
            <option value="">Wszystkie motywy</option>
            {Object.entries(stats?.available_themes ?? {}).map(([t, n]) => (
              <option key={t} value={t}>
                {THEME_LABEL[t] ?? t} ({n})
              </option>
            ))}
          </Select>
        </div>
      </div>

      {loading ? (
        <div className="flex justify-center py-20">
          <Spinner />
        </div>
      ) : !data?.position ? (
        <Card>
          <Empty title={stats?.positions ? "Na dziś wszystko powtórzone" : "Brak pozycji treningowych"}>
            {stats?.positions
              ? "Wszystkie pozycje mają termin powtórki w przyszłości. Zagraj kilka partii albo wróć jutro."
              : "Pozycje powstają automatycznie z Twoich błędów i poważnych błędów po analizie partii. Zsynchronizuj konta albo zaimportuj PGN i poczekaj na analizę."}
          </Empty>
        </Card>
      ) : (
        <Trainer key={data.position.id} data={data} onNext={() => load(theme)} />
      )}
    </div>
  );
}

function Trainer({ data, onNext }: { data: TrainingNext; onNext: () => void }) {
  const pos = data.position!;
  const startedAt = useRef(Date.now());
  const [threats, setThreats] = useState("");
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [chosen, setChosen] = useState<string | null>(null);
  const [plan, setPlan] = useState("");
  const [evaluation, setEvaluation] = useState("");
  const [tries, setTries] = useState(0);
  const [hints, setHints] = useState<string[][]>([]);
  const [lastCheck, setLastCheck] = useState<MoveCheck | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CompleteResult | null>(null);
  const [boardKey, setBoardKey] = useState(0);

  const legalCount = useMemo(() => new Chess(pos.fen).moves().length, [pos.fen]);
  const minCandidates = Math.min(2, legalCount);

  function onBoardMove(from: string, to: string, promotion?: string) {
    const chess = new Chess(pos.fen);
    const m = chess.move({ from, to, promotion });
    const uci = from + to + (promotion ?? "");
    setCandidates((cs) => (cs.some((c) => c.uci === uci) || cs.length >= 5 ? cs : [...cs, { uci, san: m.san }]));
    setChosen((c) => c ?? uci);
    setBoardKey((k) => k + 1); // szachownica wraca do pozycji wyjściowej
  }

  function removeCandidate(uci: string) {
    setCandidates((cs) => cs.filter((c) => c.uci !== uci));
    if (chosen === uci) setChosen(null);
  }

  async function getHint() {
    const level = hints.length + 1;
    setBusy(true);
    try {
      const h = await api<{ items: string[] }>(`/api/training/${pos.id}/hint`, {
        method: "POST",
        body: JSON.stringify({ level }),
      });
      setHints((hs) => [...hs, h.items]);
    } finally {
      setBusy(false);
    }
  }

  async function complete(gaveUp: boolean, triesUsed: number) {
    setBusy(true);
    try {
      const res = await api<CompleteResult>(`/api/training/${pos.id}/complete`, {
        method: "POST",
        body: JSON.stringify({
          threats,
          candidates: candidates.map((c) => c.uci),
          chosen_uci: chosen,
          plan,
          evaluation,
          tries: Math.max(1, triesUsed),
          hints_used: hints.length,
          time_ms: Date.now() - startedAt.current,
          gave_up: gaveUp,
        }),
      });
      setResult(res);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Błąd zapisu próby");
    } finally {
      setBusy(false);
    }
  }

  async function check() {
    setError(null);
    if (!threats.trim()) return setError("Najpierw odpowiedz: co grozi przeciwnik? Jeśli nic, napisz to.");
    if (candidates.length < minCandidates) return setError(`Zagraj na szachownicy co najmniej ${minCandidates} ruchy kandydatów.`);
    if (!chosen) return setError("Wybierz kandydata, którego grasz.");
    if (!plan.trim()) return setError("Napisz, jak odpowie przeciwnik i jaki masz plan.");
    setBusy(true);
    const n = tries + 1;
    setTries(n);
    try {
      const res = await api<MoveCheck>(`/api/training/${pos.id}/check`, {
        method: "POST",
        body: JSON.stringify({ uci: chosen }),
      });
      setLastCheck(res);
      if (res.correct) await complete(false, n);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Błąd sprawdzania ruchu");
    } finally {
      setBusy(false);
    }
  }

  if (result) return <ResultView pos={pos} result={result} onNext={onNext} />;

  const orientation = pos.color;
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,560px)_1fr]">
      <div className="space-y-3">
        <Board key={boardKey} fen={pos.fen} orientation={orientation} interactive onMove={onBoardMove} />
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
          <Badge>{data.queue.kind === "review" ? "Powtórka" : "Nowa pozycja"}</Badge>
          <Badge>{PHASE[pos.phase]}</Badge>
          <Badge>Trudność {pos.difficulty}/5</Badge>
          {pos.game && (
            <span>
              Twoja partia {pos.game.time_class ? TIME_CLASS[pos.game.time_class] : ""} z {pos.game.opponent ?? "?"}
              {pos.game.opponent_rating ? ` (${pos.game.opponent_rating})` : ""}, {fmtDate(pos.game.played_at)}
            </span>
          )}
        </div>
      </div>

      <Card>
        <CardHeader
          title={`${pos.color === "white" ? "Białe" : "Czarne"} na ruchu (${pos.move_label})`}
          subtitle="W tej pozycji popełniłeś w partii błąd. Znajdź lepszy ruch, ale najpierw przejdź przez schemat myślenia."
        />
        <div className="space-y-5 p-5 text-sm">
          <Field n={1} label="Co grozi przeciwnik? Czy Twój król jest bezpieczny?">
            <textarea
              value={threats}
              onChange={(e) => setThreats(e.target.value)}
              rows={2}
              className="w-full rounded-lg border border-border bg-bg p-2.5 outline-none focus:border-accent"
              placeholder="np. hetman i goniec celują w f7; mój król jest bezpieczny"
            />
          </Field>

          <Field n={2} label="Ruchy kandydaci: zagraj je na szachownicy (2-5), szachy i bicia najpierw">
            {candidates.length === 0 ? (
              <p className="text-xs text-muted">Przesuń figurę na szachownicy, żeby dodać kandydata.</p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {candidates.map((c) => (
                  <label
                    key={c.uci}
                    className={clsx(
                      "flex cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-1.5 font-mono",
                      chosen === c.uci ? "border-accent bg-accent/10" : "border-border bg-bg",
                    )}
                  >
                    <input type="radio" name="chosen" checked={chosen === c.uci} onChange={() => setChosen(c.uci)} />
                    <Fig san={c.san} />
                    <button onClick={() => removeCandidate(c.uci)} className="text-muted hover:text-bad" aria-label="Usuń">
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </label>
                ))}
              </div>
            )}
            <p className="mt-1.5 text-xs text-muted">Zaznaczony kandydat to ruch, który grasz.</p>
          </Field>

          <Field n={3} label="Jak odpowie przeciwnik na Twój ruch i co dalej? Jaki masz plan?">
            <textarea
              value={plan}
              onChange={(e) => setPlan(e.target.value)}
              rows={3}
              className="w-full rounded-lg border border-border bg-bg p-2.5 outline-none focus:border-accent"
              placeholder="np. po moim ruchu przeciwnik musi bronić wieży, wtedy biję piona na e5"
            />
          </Field>

          <Field n={4} label="Ocena pozycji">
            <Select value={evaluation} onChange={(e) => setEvaluation(e.target.value)}>
              {EVALUATIONS.map((e) => (
                <option key={e} value={e}>
                  {e || "Wybierz…"}
                </option>
              ))}
            </Select>
          </Field>

          {lastCheck && !lastCheck.correct && (
            <div className="rounded-lg border border-bad/40 bg-bad/5 p-3">
              <p>
                <span className="font-mono"><Fig san={lastCheck.san} /></span> nie działa (tracisz {lastCheck.loss.toFixed(0)} pkt
                szansy wygranej).
                {lastCheck.reply && lastCheck.reply.length > 0 && (
                  <>
                    {" "}
                    Przeciwnik odpowiada <CoachText text={`[[${lastCheck.reply[0]}]]`} />. Zobacz dlaczego i spróbuj innego
                    kandydata.
                  </>
                )}
              </p>
            </div>
          )}

          {hints.length > 0 && (
            <div className="space-y-1 rounded-lg border border-warn/40 bg-warn/5 p-3">
              {hints.flat().map((h, i) => (
                <p key={i} className="flex gap-2">
                  <Lightbulb className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn" />
                  {h}
                </p>
              ))}
            </div>
          )}

          {error && <p className="text-bad">{error}</p>}

          <div className="flex flex-wrap gap-2 border-t border-border pt-4">
            <Button variant="primary" onClick={check} disabled={busy}>
              {busy ? <Spinner /> : <Play className="h-4 w-4" />}
              Sprawdź ruch
            </Button>
            <Button onClick={getHint} disabled={busy || hints.length >= 2}>
              <Lightbulb className="h-4 w-4" />
              {hints.length === 0 ? "Podpowiedź" : hints.length === 1 ? "Mocniejsza podpowiedź" : "Bez więcej podpowiedzi"}
            </Button>
            <Button variant="ghost" onClick={() => complete(true, Math.max(1, tries))} disabled={busy || tries + hints.length === 0}>
              <Eye className="h-4 w-4" />
              Pokaż rozwiązanie
            </Button>
          </div>
          {tries + hints.length === 0 && (
            <p className="text-xs text-muted">Rozwiązanie odblokuje się po pierwszej próbie albo podpowiedzi.</p>
          )}
        </div>
      </Card>
    </div>
  );
}

function Field({ n, label, children }: { n: number; label: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="mb-1.5 flex items-center gap-2 text-xs font-medium">
        <span className="flex h-5 w-5 items-center justify-center rounded-full bg-panel2 text-[11px]">{n}</span>
        {label}
      </div>
      {children}
    </div>
  );
}

function ResultView({
  pos,
  result,
  onNext,
}: {
  pos: NonNullable<TrainingNext["position"]>;
  result: CompleteResult;
  onNext: () => void;
}) {
  const sol = result.solution;
  const main = sol.solutions[0];
  // krokowe odtwarzanie głównego wariantu na szachownicy
  const fens = useMemo(() => {
    const chess = new Chess(pos.fen);
    const out = [{ fen: pos.fen, last: null as [string, string] | null }];
    for (const san of main.line) {
      try {
        const m = chess.move(san);
        out.push({ fen: chess.fen(), last: [m.from, m.to] });
      } catch {
        break;
      }
    }
    return out;
  }, [pos.fen, main.line]);
  const [step, setStep] = useState(0);
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [fbBusy, setFbBusy] = useState(false);
  const [fbError, setFbError] = useState<string | null>(null);

  const arrows =
    step === 0
      ? [
          { from: main.uci.slice(0, 2), to: main.uci.slice(2, 4), brush: "green" as const },
          { from: sol.played_uci.slice(0, 2), to: sol.played_uci.slice(2, 4), brush: "red" as const },
        ]
      : [];

  async function askCoach() {
    setFbBusy(true);
    setFbError(null);
    try {
      setFeedback(await api<Feedback>(`/api/training/attempts/${result.attempt_id}/feedback`, { method: "POST" }));
    } catch (e) {
      setFbError(e instanceof ApiError ? e.message : "Nie udało się pobrać komentarza");
    } finally {
      setFbBusy(false);
    }
  }

  const threat = sol.facts?.threat;
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,560px)_1fr]">
      <div className="space-y-3">
        <Board fen={fens[step].fen} orientation={pos.color} lastMove={fens[step].last} arrows={arrows} interactive={false} />
        <div className="flex items-center justify-center gap-2">
          <Button size="sm" onClick={() => setStep((s) => Math.max(0, s - 1))} disabled={step === 0} aria-label="Wstecz">
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <span className="w-28 text-center text-xs text-muted">
            Wariant: {step}/{fens.length - 1}
          </span>
          <Button
            size="sm"
            onClick={() => setStep((s) => Math.min(fens.length - 1, s + 1))}
            disabled={step >= fens.length - 1}
            aria-label="Dalej"
          >
            <ChevronRight className="h-4 w-4" />
          </Button>
        </div>
      </div>

      <div className="space-y-4">
        <Card className={clsx("p-5", result.solved ? "border-good/40" : "border-bad/40")}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className={clsx("text-lg font-semibold", result.solved ? "text-good" : "text-bad")}>
                {result.solved ? "Rozwiązane" : "Nie rozwiązane"}
              </div>
              <div className="text-xs text-muted">
                {result.error_type && <>Rodzaj błędu: {ERROR_TYPE_LABEL[result.error_type] ?? result.error_type}. </>}
                Następna powtórka: {fmtDate(result.next_review)}
              </div>
            </div>
            <Button variant="primary" onClick={onNext}>
              Następna pozycja
            </Button>
          </div>
        </Card>

        <Card>
          <CardHeader title="Rozwiązanie (Stockfish)" subtitle={`Szansa wygranej po najlepszym ruchu: ${sol.best_win.toFixed(0)}%`} />
          <div className="space-y-4 p-5 text-sm">
            <div className="flex flex-wrap gap-1.5">
              {sol.themes.map((t) => (
                <Badge key={t} className="border-accent/40 text-accent">
                  {THEME_LABEL[t] ?? t}
                </Badge>
              ))}
            </div>
            {sol.solutions.map((s, i) => (
              <div key={s.uci}>
                <div className="text-xs text-muted">{i === 0 ? "Najlepszy wariant" : "Też dobre"} · {s.win.toFixed(0)}%</div>
                <SanLine sans={s.line} startFen={pos.fen} />
              </div>
            ))}
            <div>
              <div className="text-xs text-muted">W partii zagrałeś · {sol.played_win.toFixed(0)}%</div>
              <SanLine sans={[sol.played_san, ...sol.refutation.slice(0, 5)]} startFen={pos.fen} />
            </div>
            {threat && (
              <div>
                <div className="text-xs text-muted">
                  Groźba przeciwnika (gdyby był na ruchu){threat.serious ? " · poważna" : ""}
                </div>
                <SanLine sans={threat.line} startFen={nullMoveFen(pos.fen)} />
              </div>
            )}
          </div>
        </Card>

        {result.candidates.length > 0 && (
          <Card>
            <CardHeader title="Twoi kandydaci według silnika" />
            <table className="w-full text-sm">
              <tbody>
                {result.candidates.map((c) => (
                  <tr key={c.uci} className="border-t border-border first:border-t-0">
                    <td className="px-5 py-2 font-mono"><Fig san={c.san} /></td>
                    <td className={clsx("px-2 py-2 tabular-nums", c.correct ? "text-good" : "text-bad")}>
                      {c.win.toFixed(0)}%
                    </td>
                    <td className="px-5 py-2 text-xs text-muted">
                      {c.correct ? "działa" : c.reply?.length ? <>odpowiedź: <Fig san={c.reply[0]} /></> : "słabszy"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}

        <Card>
          <CardHeader
            title="Komentarz trenera"
            subtitle="Ocena Twojego procesu myślenia, oparta wyłącznie na danych silnika"
            action={
              !feedback && (
                <Button size="sm" onClick={askCoach} disabled={fbBusy}>
                  {fbBusy ? <Spinner /> : <MessageSquareText className="h-3.5 w-3.5" />}
                  Poproś o komentarz
                </Button>
              )
            }
          />
          <div className="p-5 text-sm">
            {fbError && <p className="text-bad">{fbError}</p>}
            {!feedback && !fbError && <p className="text-xs text-muted">Trener porówna Twoje odpowiedzi z analizą silnika.</p>}
            {feedback && (
              <div className="space-y-3">
                <p className="font-medium">
                  <CoachText text={feedback.verdict} />
                </p>
                <FbRow title="Groźby" text={feedback.threats} />
                <FbRow title="Kandydaci" text={feedback.candidates} />
                <FbRow title="Liczenie" text={feedback.calculation} />
                <FbRow title="Plan" text={feedback.plan} />
                <div className="rounded-md border border-border bg-bg p-3">
                  <div className="text-xs text-muted">Najważniejszy błąd</div>
                  <CoachText text={feedback.main_error} className="mt-0.5 block font-medium" />
                </div>
                <div>
                  <div className="text-xs text-muted">Następnym razem</div>
                  <ul className="mt-1 list-disc space-y-1 pl-5">
                    {feedback.next_time.map((t, i) => (
                      <li key={i}>
                        <CoachText text={t} />
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </div>
        </Card>

        <Card className="p-5">
          <div className="text-xs font-medium text-muted">Schemat myślenia</div>
          <ol className="mt-2 list-decimal space-y-0.5 pl-5 text-sm">
            {CHECKLIST.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ol>
          {pos.game && (
            <Link href={`/games/${pos.game.id}`} className="mt-3 inline-block text-xs text-accent hover:underline">
              Otwórz całą partię
            </Link>
          )}
        </Card>
      </div>
    </div>
  );
}

function FbRow({ title, text }: { title: string; text: string }) {
  if (!text) return null;
  return (
    <div>
      <div className="text-xs text-muted">{title}</div>
      <CoachText text={text} className="mt-0.5 block" />
    </div>
  );
}

function nullMoveFen(fen: string): string {
  const parts = fen.split(" ");
  parts[1] = parts[1] === "w" ? "b" : "w";
  parts[3] = "-";
  if (parts[1] === "w") parts[5] = String(Number(parts[5]) + 1);
  return parts.join(" ");
}
