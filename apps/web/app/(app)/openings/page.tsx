"use client";

import clsx from "clsx";
import { ChevronDown, ChevronRight, Dumbbell } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { SanLine } from "@/components/coach/CoachText";
import { Drill } from "@/components/openings/Drill";
import { Badge, Button, Card, CardHeader, Empty, Spinner, Stat } from "@/components/ui";
import { api, type Opening, type RepertoireLine, type RepertoireReport } from "@/lib/api";
import { fmtDate } from "@/lib/labels";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const KIND_LABEL: Record<string, string> = { main: "główna", sideline: "boczna", trap: "pułapka" };
type Color = "white" | "black";

function lineStatus(l: RepertoireLine) {
  if (!l.enabled) return <span className="text-muted">wyłączona</span>;
  if (l.is_new) return <span className="text-muted">nowa</span>;
  if (l.due) return <span className="text-warn">do powtórki</span>;
  return <span className="text-muted">powtórka {fmtDate(l.due_at)}</span>;
}

function Section({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <h4 className="mb-1.5 text-xs font-medium uppercase tracking-wide text-muted">{title}</h4>
      <ul className="list-disc space-y-1 pl-5 text-sm">
        {items.map((t) => (
          <li key={t}>{t}</li>
        ))}
      </ul>
    </div>
  );
}

function OpeningCard({
  op,
  onDrill,
  onToggle,
}: {
  op: Opening;
  onDrill: (opening: string) => void;
  onToggle: (l: RepertoireLine) => void;
}) {
  const [open, setOpen] = useState(false);
  const due = op.lines.filter((l) => l.enabled && l.due && !l.is_new).length;
  const learned = op.lines.filter((l) => l.successes > 0).length;
  return (
    <Card>
      <button className="flex w-full items-start gap-3 p-5 text-left" onClick={() => setOpen(!open)}>
        {open ? <ChevronDown className="mt-0.5 h-4 w-4 shrink-0" /> : <ChevronRight className="mt-0.5 h-4 w-4 shrink-0" />}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{op.name}</span>
            <Badge>{op.eco}</Badge>
            {due > 0 && <Badge className="border-warn/40 text-warn">{due} do powtórki</Badge>}
          </div>
          <p className="mt-1 text-sm text-muted">{op.summary}</p>
        </div>
        <span className="shrink-0 text-xs text-muted">
          {learned}/{op.lines.length} linii
        </span>
      </button>
      {open && (
        <div className="space-y-5 border-t border-border p-5">
          <div className="grid gap-5 md:grid-cols-2">
            <Section title="Najważniejsze idee" items={op.ideas} />
            <Section title="Typowe plany" items={op.plans} />
            <Section title="Struktury pionkowe" items={op.structures} />
            <Section title="Typowe błędy" items={op.typical_mistakes} />
          </div>
          <div>
            <h4 className="mb-1.5 text-xs font-medium uppercase tracking-wide text-muted">Przejście do gry środkowej</h4>
            <p className="text-sm">{op.middlegame}</p>
          </div>
          <div>
            <div className="mb-2 flex items-center justify-between">
              <h4 className="text-xs font-medium uppercase tracking-wide text-muted">Linie</h4>
              <Button size="sm" variant="primary" onClick={() => onDrill(op.key)}>
                <Dumbbell className="h-4 w-4" /> Ćwicz ten debiut
              </Button>
            </div>
            <div className="divide-y divide-border rounded-lg border border-border">
              {op.lines.map((l) => (
                <div key={l.id} className={clsx("space-y-1 p-3", !l.enabled && "opacity-50")}>
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <span className="font-medium">{l.name}</span>
                    <Badge>{KIND_LABEL[l.kind]}</Badge>
                    <span className="flex-1 text-xs">{lineStatus(l)}</span>
                    <label className="flex items-center gap-1.5 text-xs text-muted">
                      <input type="checkbox" checked={l.enabled} onChange={() => onToggle(l)} /> w treningu
                    </label>
                  </div>
                  <div className="text-sm leading-7">
                    <SanLine sans={l.moves_san} startFen={START} />
                  </div>
                  {l.comment && <p className="text-xs text-muted">{l.comment}</p>}
                  {l.priority_reason && <p className="text-xs text-warn">{l.priority_reason}</p>}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </Card>
  );
}

function Report({ r }: { r: RepertoireReport }) {
  if (r.games_checked === 0)
    return (
      <Card>
        <Empty title="Brak partii do porównania">Po synchronizacji partii pokażę, gdzie zszedłeś z repertuaru.</Empty>
      </Card>
    );
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Sprawdzone partie" value={r.games_checked} />
        <Stat label="Poza repertuarem" value={r.outside_repertoire} hint="zejście w 1. ruchu" />
        <Stat label="Twoje zejścia z linii" value={r.deviations.length} />
        <Stat label="Nowości przeciwników" value={r.opponent_novelties.length} hint="ruchy spoza repertuaru" />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Gdzie zszedłeś z repertuaru" subtitle="Te linie trafiają na początek kolejki powtórek." />
          <div className="divide-y divide-border">
            {r.deviations.length === 0 && <p className="p-5 text-sm text-muted">Brak zejść. Grasz zgodnie z repertuarem.</p>}
            {r.deviations.slice(0, 12).map((d) => (
              <Link key={d.game_id + d.ply} href={`/games/${d.game_id}`} className="block p-4 text-sm hover:bg-panel2">
                <div className="flex justify-between gap-2">
                  <span>
                    Zagrałeś <b>{d.move}</b>, w repertuarze: <b>{d.expected.join(" / ")}</b>
                  </span>
                  <span className="text-xs text-muted">{fmtDate(d.played_at)}</span>
                </div>
                <div className="text-xs text-muted">
                  {d.color === "white" ? "Białe" : "Czarne"} vs {d.opponent ?? "?"} · {d.lines.join(", ")}
                </div>
              </Link>
            ))}
          </div>
        </Card>
        <Card>
          <CardHeader title="Debiuty w Twoich partiach" subtitle="Wynik i średnia liczba ruchów zagranych z repertuaru." />
          <div className="divide-y divide-border">
            {r.openings.map((o) => (
              <div key={o.key} className="flex items-center justify-between p-4 text-sm">
                <span>{o.name}</span>
                <span className="text-xs text-muted">
                  {o.games} partii · wynik {o.score_pct ?? "-"}% · {o.avg_book_moves} ruchów z repertuaru
                </span>
              </div>
            ))}
          </div>
          {r.opponent_novelties.length > 0 && (
            <div className="border-t border-border p-4">
              <h4 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Ruchy przeciwników spoza repertuaru</h4>
              <ul className="space-y-1 text-sm">
                {r.opponent_novelties.slice(0, 8).map((n) => (
                  <li key={n.fen + n.move}>
                    {n.opening}: <b>{n.move}</b> ({n.count}×), znamy: {n.known.join(", ")}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

export default function OpeningsPage() {
  const [color, setColor] = useState<Color>("white");
  const [tab, setTab] = useState<"repertoire" | "drill" | "report">("repertoire");
  const [openings, setOpenings] = useState<Opening[] | null>(null);
  const [report, setReport] = useState<RepertoireReport | null>(null);
  const [drillOpening, setDrillOpening] = useState<string | null>(null);
  const [line, setLine] = useState<RepertoireLine | null | undefined>(undefined);

  const loadOpenings = useCallback(() => api<Opening[]>("/api/openings").then(setOpenings), []);
  const loadLine = useCallback(async (c: Color, op: string | null) => {
    setLine(undefined);
    const qs = new URLSearchParams({ color: c });
    if (op) qs.set("opening", op);
    const r = await api<{ line: RepertoireLine | null }>(`/api/openings/drill/next?${qs}`);
    setLine(r.line);
  }, []);

  useEffect(() => {
    loadOpenings().catch(() => setOpenings([]));
  }, [loadOpenings]);
  useEffect(() => {
    if (tab === "drill") loadLine(color, drillOpening).catch(() => setLine(null));
    if (tab === "report" && !report) api<RepertoireReport>("/api/openings/report").then(setReport).catch(() => undefined);
  }, [tab, color, drillOpening, loadLine, report]);

  async function toggle(l: RepertoireLine) {
    await api(`/api/openings/lines/${l.id}`, { method: "PATCH", body: JSON.stringify({ enabled: !l.enabled }) });
    await loadOpenings();
  }

  const mine = (openings ?? []).filter((o) => o.color === color);
  const due = mine.flatMap((o) => o.lines).filter((l) => l.enabled && l.due && !l.is_new).length;
  const drillName = drillOpening ? openings?.find((o) => o.key === drillOpening)?.name : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Debiuty</h1>
          <p className="mt-1 text-sm text-muted">
            Krótki, solidny repertuar. Uczysz się idei i kilku linii, a powtórki wracają w odstępach (SM-2).
          </p>
        </div>
        <div className="flex flex-wrap gap-3 text-xs">
          <div className="flex rounded-lg border border-border p-0.5">
            {(["white", "black"] as Color[]).map((c) => (
              <button
                key={c}
                onClick={() => {
                  setColor(c);
                  setDrillOpening(null);
                }}
                className={clsx("rounded-md px-3 py-1", color === c ? "bg-panel2 text-fg" : "text-muted hover:text-fg")}
              >
                {c === "white" ? "Białe" : "Czarne"}
              </button>
            ))}
          </div>
          <div className="flex rounded-lg border border-border p-0.5">
            {(
              [
                ["repertoire", "Repertuar"],
                ["drill", "Ćwicz"],
                ["report", "Moje partie vs repertuar"],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                onClick={() => setTab(k)}
                className={clsx("rounded-md px-3 py-1", tab === k ? "bg-panel2 text-fg" : "text-muted hover:text-fg")}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {!openings ? (
        <Spinner />
      ) : tab === "repertoire" ? (
        <div className="space-y-3">
          <p className="text-sm text-muted">
            {mine.length} debiutów, {mine.reduce((n, o) => n + o.lines.length, 0)} linii · do powtórki: {due}
          </p>
          {mine.map((op) => (
            <OpeningCard
              key={op.key}
              op={op}
              onToggle={toggle}
              onDrill={(k) => {
                setDrillOpening(k);
                setTab("drill");
              }}
            />
          ))}
        </div>
      ) : tab === "drill" ? (
        <div className="space-y-3">
          {drillName && (
            <p className="text-sm text-muted">
              Tylko: {drillName}.{" "}
              <button className="underline" onClick={() => setDrillOpening(null)}>
                Pokaż wszystkie
              </button>
            </p>
          )}
          {line === undefined ? (
            <Spinner />
          ) : line === null ? (
            <Card>
              <Empty title="Na dziś wszystko powtórzone">Wszystkie włączone linie mają termin w przyszłości. Wróć jutro.</Empty>
            </Card>
          ) : (
            <Drill
              key={line.id + String(line.attempts)}
              line={line}
              onNext={() => {
                loadLine(color, drillOpening).catch(() => setLine(null));
                loadOpenings().catch(() => undefined);
              }}
            />
          )}
        </div>
      ) : report ? (
        <Report r={report} />
      ) : (
        <Spinner />
      )}
    </div>
  );
}
