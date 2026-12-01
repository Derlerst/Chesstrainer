"use client";

import clsx from "clsx";
import { ArrowDownRight, ArrowUpRight, Bot, CheckCircle2, Circle, Minus, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Button, Card, CardHeader, Empty, Input, Spinner, Stat } from "@/components/ui";
import {
  api,
  type ProgressHistory,
  type Recurring,
  type Roadmap,
  type WeekPlan,
  type WeeklyReport,
} from "@/lib/api";
import { ERROR_TYPE_LABEL, fmtDate, TAG_LABEL } from "@/lib/labels";

const AXIS = { stroke: "hsl(220 9% 45%)", fontSize: 11 };
const GRID = "hsl(222 12% 18%)";
const TOOLTIP = { background: "hsl(222 16% 11%)", border: "1px solid hsl(222 12% 20%)", fontSize: 12, borderRadius: 8 };
const AREA_COLOR: Record<string, string> = {
  tactics: "hsl(152 60% 48%)",
  openings: "hsl(210 80% 62%)",
  middlegame: "hsl(38 90% 58%)",
  endgames: "hsl(280 55% 66%)",
};
const AREA_LABEL: Record<string, string> = {
  tactics: "Taktyka",
  openings: "Debiuty",
  middlegame: "Gra środkowa",
  endgames: "Końcówki",
  play: "Partie",
};
const TABS = [
  ["progress", "Postępy"],
  ["plan", "Plan tygodnia"],
  ["roadmap", "Plan 12 miesięcy"],
  ["reports", "Raporty tygodniowe"],
] as const;
type Tab = (typeof TABS)[number][0];

const shortDate = (iso: string) => new Date(iso).toLocaleDateString("pl-PL", { day: "2-digit", month: "2-digit" });

// mniej błędów = lepiej
function TrendIcon({ trend }: { trend: string }) {
  if (trend === "better") return <ArrowDownRight className="h-4 w-4 text-good" aria-label="lepiej" />;
  if (trend === "worse") return <ArrowUpRight className="h-4 w-4 text-bad" aria-label="gorzej" />;
  if (trend === "same") return <Minus className="h-4 w-4 text-muted" aria-label="bez zmian" />;
  return <span className="text-xs text-muted">—</span>;
}

function ProgressTab() {
  const [h, setH] = useState<ProgressHistory | null>(null);
  const [rec, setRec] = useState<Recurring | null>(null);
  useEffect(() => {
    api<ProgressHistory>("/api/progress/history").then(setH).catch(() => undefined);
    api<Recurring>("/api/progress/recurring").then(setRec).catch(() => undefined);
  }, []);
  if (!h || !rec) return <Spinner />;
  const weeks = h.weeks.map((w) => ({
    ...w,
    label: shortDate(w.week),
    ...Object.fromEntries(Object.keys(AREA_COLOR).map((a) => [a, w.minutes_by_area[a] ?? 0])),
  }));
  const last4 = h.weeks.slice(-4);
  const studied = last4.reduce((n, w) => n + w.study_minutes, 0);
  const games = last4.reduce((n, w) => n + w.games, 0);
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Nauka (4 tygodnie)" value={`${Math.round(studied / 60)} h ${studied % 60} min`} hint="czas z ćwiczeń" />
        <Stat label="Partie (4 tygodnie)" value={games} />
        <Stat label="Poziom taktyki" value={`${h.adaptive.tactics_level}/5`} hint="dobierany do skuteczności" />
        <Stat
          label="Końcówki: poziom"
          value={`${h.adaptive.endgame_level}/8`}
          hint={`nowe linie debiutowe: ${h.adaptive.new_lines_per_day}/dzień`}
        />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Błędy na 100 ruchów" subtitle="Ocena Stockfisha, tylko Twoje ruchy. Niżej = lepiej." />
          <div className="h-64 p-4">
            <ResponsiveContainer>
              <LineChart data={weeks}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="label" {...AXIS} />
                <YAxis {...AXIS} width={32} />
                <Tooltip contentStyle={TOOLTIP} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line dataKey="errors_per_100" name="Błędy + podstawki" stroke="hsl(38 90% 58%)" dot={false} connectNulls />
                <Line dataKey="blunders_per_100" name="Podstawki" stroke="hsl(0 70% 60%)" dot={false} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <CardHeader title="Czas nauki tygodniowo" subtitle="Minuty z ćwiczeń, według obszaru." />
          <div className="h-64 p-4">
            <ResponsiveContainer>
              <BarChart data={weeks}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="label" {...AXIS} />
                <YAxis {...AXIS} width={32} />
                <Tooltip contentStyle={TOOLTIP} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                {Object.entries(AREA_COLOR).map(([a, c]) => (
                  <Bar key={a} dataKey={a} name={AREA_LABEL[a]} stackId="m" fill={c} />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <CardHeader title="Dokładność i wynik" subtitle="Średnia z partii w tygodniu." />
          <div className="h-64 p-4">
            <ResponsiveContainer>
              <LineChart data={weeks}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="label" {...AXIS} />
                <YAxis {...AXIS} width={32} domain={[0, 100]} />
                <Tooltip contentStyle={TOOLTIP} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line dataKey="accuracy" name="Dokładność %" stroke="hsl(152 60% 48%)" dot={false} connectNulls />
                <Line dataKey="score_pct" name="Wynik %" stroke="hsl(210 80% 62%)" dot={false} connectNulls />
                <Line dataKey="training_success_pct" name="Skuteczność ćwiczeń %" stroke="hsl(280 55% 66%)" dot={false} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <CardHeader
            title="Powtarzające się błędy"
            subtitle={
              `Ostatnie ${rec.window_days} dni (${rec.moves_recent} ruchów) vs 8 tygodni wcześniej (${rec.moves_before}).` +
              (rec.enough_data ? "" : ` Trend pokażę od ${rec.min_moves} ruchów w każdym okresie.`)
            }
          />
          <table className="w-full text-sm">
            <thead className="text-xs text-muted">
              <tr className="border-y border-border">
                <th className="px-5 py-2 text-left font-normal">Obszar / motyw</th>
                <th className="px-2 py-2 text-right font-normal">teraz /100</th>
                <th className="px-2 py-2 text-right font-normal">wcześniej</th>
                <th className="px-5 py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {[...rec.areas, ...rec.tags.map((t) => ({ ...t, label: `· ${TAG_LABEL[t.key] ?? t.key}` }))].map((r) => (
                <tr key={r.label}>
                  <td className="px-5 py-2">{r.label}</td>
                  <td className="px-2 py-2 text-right">{r.recent ?? "—"}</td>
                  <td className="px-2 py-2 text-right text-muted">{r.before ?? "—"}</td>
                  <td className="px-5 py-2">
                    <TrendIcon trend={r.trend} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {rec.thinking.length > 0 && (
            <div className="border-t border-border p-5">
              <h4 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Błędy myślenia w treningu</h4>
              <ul className="space-y-1 text-sm">
                {rec.thinking.map((t) => (
                  <li key={t.key} className="flex items-center gap-2">
                    <span className="flex-1">{ERROR_TYPE_LABEL[t.key] ?? t.key}</span>
                    <span className="text-xs text-muted">
                      {t.recent_pct ?? "—"}% prób (wcześniej {t.before_pct ?? "—"}%)
                    </span>
                    <TrendIcon trend={t.trend} />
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

function PlanTab() {
  const [plan, setPlan] = useState<WeekPlan | null>(null);
  const [hours, setHours] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<WeekPlan>("/api/progress/plan")
      .then((p) => {
        setPlan(p);
        setHours(String(p.weekly_hours));
      })
      .catch(() => undefined);
  }, []);
  async function save() {
    setBusy(true);
    try {
      setPlan(await api<WeekPlan>("/api/progress/plan/settings", { method: "PUT", body: JSON.stringify({ weekly_hours: Number(hours) }) }));
    } finally {
      setBusy(false);
    }
  }
  async function rebuild() {
    setBusy(true);
    try {
      setPlan(await api<WeekPlan>("/api/progress/plan/rebuild", { method: "POST" }));
    } finally {
      setBusy(false);
    }
  }
  if (!plan) return <Spinner />;
  const pct = Math.min(100, Math.round((100 * plan.progress.total_minutes) / plan.weekly_minutes));
  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-center gap-6 p-5">
        <div className="min-w-[220px] flex-1">
          <div className="text-sm text-muted">Tydzień od {fmtDate(plan.week_start)}</div>
          <div className="mt-1 text-2xl font-semibold">
            {Math.round(plan.progress.total_minutes / 60)} h {plan.progress.total_minutes % 60} min{" "}
            <span className="text-base font-normal text-muted">z {plan.weekly_minutes / 60} h</span>
          </div>
          <div className="mt-2 h-2 rounded-full bg-panel2">
            <div className="h-2 rounded-full bg-accent" style={{ width: `${pct}%` }} />
          </div>
          <div className="mt-1 text-xs text-muted">
            {pct}% planu nauki · partie w tym tygodniu: {plan.progress.games}
          </div>
        </div>
        <div className="flex items-end gap-2">
          <label className="text-xs text-muted">
            Godzin tygodniowo
            <Input className="mt-1 w-24" type="number" min={1} max={40} step={0.5} value={hours} onChange={(e) => setHours(e.target.value)} />
          </label>
          <Button onClick={save} disabled={busy || Number(hours) === plan.weekly_hours}>
            Zapisz
          </Button>
          <Button variant="ghost" onClick={rebuild} disabled={busy} title="Przelicz plan na nowych danych">
            <RefreshCw className="h-4 w-4" /> Przelicz
          </Button>
        </div>
      </Card>
      <p className="text-sm text-muted">
        Czas dzielę według tego, gdzie tracisz punkty w partiach (Stockfish) i jak idą Ci ćwiczenia. 20% zostaje na partie,
        bo bez nich nie sprawdzisz, czy trening działa.
      </p>
      <div className="grid gap-4 lg:grid-cols-2">
        {plan.areas.map((a) => {
          const done = plan.progress.minutes[a.area] ?? 0;
          return (
            <Card key={a.area}>
              <CardHeader
                title={a.label}
                subtitle={a.reason}
                action={
                  <span className="whitespace-nowrap text-sm">
                    {a.area === "play" ? `${plan.progress.games} partii` : `${done}/${a.minutes} min`}
                  </span>
                }
              />
              {a.area !== "play" && (
                <div className="mx-5 h-1.5 rounded-full bg-panel2">
                  <div
                    className="h-1.5 rounded-full"
                    style={{ width: `${Math.min(100, (100 * done) / Math.max(1, a.minutes))}%`, background: AREA_COLOR[a.area] }}
                  />
                </div>
              )}
              <ul className="list-disc space-y-1 p-5 pl-9 text-sm">
                {a.tasks.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            </Card>
          );
        })}
      </div>
    </div>
  );
}

function RoadmapTab() {
  const [r, setR] = useState<Roadmap | null>(null);
  useEffect(() => {
    api<Roadmap>("/api/progress/roadmap").then(setR).catch(() => undefined);
  }, []);
  if (!r) return <Spinner />;
  if (!r.started || !r.checkpoint || !r.quarters)
    return (
      <Card>
        <Empty title="Plan jeszcze nie wystartował">Otwórz zakładkę Plan tygodnia - pierwszy plan zapisuje stan wyjściowy.</Empty>
      </Card>
    );
  const met = r.checkpoint.criteria.filter((c) => c.met).length;
  return (
    <div className="space-y-4">
      <Card className="p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <div className="text-sm text-muted">Start {fmtDate(r.started)} · cel {r.target_rating}</div>
            <div className="mt-1 text-lg font-medium">
              Dzień {r.elapsed_days} z {r.horizon_days}
            </div>
          </div>
          <div className="text-sm text-muted">Punkt kontrolny: {fmtDate(r.checkpoint.date)}</div>
        </div>
        <div className="mt-3 h-2 rounded-full bg-panel2">
          <div className="h-2 rounded-full bg-accent" style={{ width: `${(100 * (r.elapsed_days ?? 0)) / (r.horizon_days ?? 365)}%` }} />
        </div>
      </Card>
      <Card>
        <CardHeader
          title={`Punkt kontrolny ${fmtDate(r.checkpoint.date)}`}
          subtitle={`Spełnione ${met} z ${r.checkpoint.criteria.length}. Mierzone na danych z ostatnich 4 tygodni.`}
        />
        <div className="divide-y divide-border border-t border-border">
          {r.checkpoint.criteria.map((c) => (
            <div key={c.label} className="flex items-center gap-3 px-5 py-3 text-sm">
              {c.met ? <CheckCircle2 className="h-4 w-4 shrink-0 text-good" /> : <Circle className="h-4 w-4 shrink-0 text-muted" />}
              <span className="flex-1">{c.label}</span>
              <span className="text-xs text-muted">
                {c.start !== null && `start ${c.start} · `}teraz {c.now ?? "—"} · cel {c.target ?? "—"}
              </span>
            </div>
          ))}
        </div>
      </Card>
      <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-4">
        {r.quarters.map((q) => (
          <Card key={q.quarter} className="p-4">
            <div className="text-xs text-muted">
              Kwartał {q.quarter} · do {fmtDate(q.until)}
            </div>
            <p className="mt-2 text-sm">{q.focus}</p>
            {q.rating && <p className="mt-2 text-xs text-muted">Orientacyjnie ok. {q.rating}</p>}
          </Card>
        ))}
      </div>
      <p className="text-xs text-muted">
        Ranking liczony liniowo od stanu startowego, osobno dla platformy i tempa. To orientacja, nie obietnica: z 700 do
        1800 w rok to bardzo ambitne tempo, dlatego punkt kontrolny mierzy głównie umiejętności.
      </p>
    </div>
  );
}

function ReportsTab() {
  const [list, setList] = useState<WeeklyReport[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => api<WeeklyReport[]>("/api/progress/reports").then(setList), []);
  useEffect(() => {
    load().catch(() => setList([]));
  }, [load]);
  async function current() {
    setBusy("new");
    await api("/api/progress/reports", { method: "POST" }).catch(() => undefined);
    await load();
    setBusy(null);
  }
  async function coach(id: string) {
    setBusy(id);
    setError(null);
    try {
      await api(`/api/progress/reports/${id}/coach`, { method: "POST" });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Błąd");
    } finally {
      setBusy(null);
    }
  }
  if (!list) return <Spinner />;
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-muted">Raport za zakończony tydzień powstaje sam w poniedziałek.</p>
        <Button onClick={current} disabled={busy !== null}>
          Raport za bieżący tydzień
        </Button>
      </div>
      {error && <p className="text-sm text-bad">{error}</p>}
      {list.length === 0 && (
        <Card>
          <Empty title="Brak raportów">Pierwszy pojawi się po pierwszym pełnym tygodniu planu.</Empty>
        </Card>
      )}
      {list.map((r) => (
        <Card key={r.id}>
          <CardHeader
            title={`Tydzień od ${fmtDate(r.week_start)}`}
            subtitle={`Partie ${r.facts.results.games} · dokładność ${r.facts.accuracy ?? "—"}% · podstawki ${r.facts.errors.blunders_per_100 ?? "—"}/100 · nauka ${r.facts.done_total} min`}
            action={
              !r.content.coach && (
                <Button size="sm" variant="ghost" onClick={() => coach(r.id)} disabled={busy !== null}>
                  <Bot className="h-4 w-4" /> {busy === r.id ? "Piszę…" : "Komentarz trenera"}
                </Button>
              )
            }
          />
          <ul className="list-disc space-y-1 px-5 pb-5 pl-9 text-sm">
            {r.content.highlights.map((h) => (
              <li key={h}>{h}</li>
            ))}
          </ul>
          {r.content.coach && (
            <div className="space-y-2 border-t border-border p-5 text-sm">
              <p>{r.content.coach.summary}</p>
              {r.content.coach.problems.length > 0 && (
                <ul className="list-disc space-y-1 pl-5 text-bad/90">
                  {r.content.coach.problems.map((p) => (
                    <li key={p}>{p}</li>
                  ))}
                </ul>
              )}
              <p className="text-xs uppercase tracking-wide text-muted">Na przyszły tydzień</p>
              <ul className="list-disc space-y-1 pl-5">
                {r.content.coach.focus.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            </div>
          )}
        </Card>
      ))}
    </div>
  );
}

export default function StatsPage() {
  const [tab, setTab] = useState<Tab>("progress");
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Statystyki i plan</h1>
          <p className="mt-1 text-sm text-muted">Postęp mierzony błędami z partii i wynikami ćwiczeń, nie tylko rankingiem.</p>
        </div>
        <div className="flex rounded-lg border border-border p-0.5 text-xs">
          {TABS.map(([k, label]) => (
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
      {tab === "progress" && <ProgressTab />}
      {tab === "plan" && <PlanTab />}
      {tab === "roadmap" && <RoadmapTab />}
      {tab === "reports" && <ReportsTab />}
    </div>
  );
}
