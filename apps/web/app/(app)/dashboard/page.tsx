"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardHeader, Empty, Select, Spinner, Stat } from "@/components/ui";
import { api, type Dashboard, type ReviewToday, type WeekPlan } from "@/lib/api";
import { fmtDate, PHASE, PLATFORM, TAG_LABEL, TIME_CLASS } from "@/lib/labels";

const AXIS = { stroke: "hsl(220 9% 45%)", fontSize: 11 };
const GRID = "hsl(222 12% 18%)";
const TOOLTIP = { background: "hsl(222 16% 11%)", border: "1px solid hsl(222 12% 20%)", fontSize: 12, borderRadius: 8 };

function ReviewCard() {
  const [r, setR] = useState<ReviewToday | null>(null);
  useEffect(() => {
    api<ReviewToday>("/api/review/today").then(setR).catch(() => undefined);
  }, []);
  if (!r) return null;
  const items = [
    { href: "/training", label: "Pozycje z partii", n: r.training },
    {
      href: "/openings",
      label: "Linie debiutowe",
      n: r.openings,
      hint: r.openings_from_games ? `${r.openings_from_games} po zejściu w partii` : undefined,
    },
    { href: "/endgames", label: "Końcówki", n: r.endgames },
  ];
  return (
    <Card>
      <CardHeader
        title="Powtórki na dziś"
        subtitle={r.total ? `${r.total} zadań. Zacznij od pozycji z własnych partii.` : "Wszystko powtórzone. Możesz brać nowy materiał."}
      />
      <div className="grid grid-cols-3 border-t border-border text-center">
        {items.map((it) => (
          <Link key={it.href} href={it.href} className="p-4 hover:bg-panel2">
            <div className="text-2xl font-semibold">{it.n}</div>
            <div className="text-xs text-muted">{it.label}</div>
            {it.hint && <div className="mt-0.5 text-[11px] text-warn">{it.hint}</div>}
          </Link>
        ))}
      </div>
    </Card>
  );
}

function PlanCard() {
  const [p, setP] = useState<WeekPlan | null>(null);
  useEffect(() => {
    api<WeekPlan>("/api/progress/plan").then(setP).catch(() => undefined);
  }, []);
  if (!p) return null;
  const pct = Math.min(100, Math.round((100 * p.progress.total_minutes) / p.weekly_minutes));
  const top = p.areas[0];
  return (
    <Card>
      <CardHeader
        title="Plan tygodnia"
        subtitle={`${p.progress.total_minutes} z ${p.weekly_minutes} min · priorytet: ${top.label.toLowerCase()}`}
        action={
          <Link href="/stats" className="text-xs text-muted hover:text-fg">
            Szczegóły
          </Link>
        }
      />
      <div className="space-y-2 px-5 pb-5">
        <div className="h-2 rounded-full bg-panel2">
          <div className="h-2 rounded-full bg-accent" style={{ width: `${pct}%` }} />
        </div>
        <p className="text-xs text-muted">{top.tasks[0]}</p>
      </div>
    </Card>
  );
}

function seriesLabel(key: string) {
  const [p, tc] = key.split(":");
  return `${PLATFORM[p] ?? p} · ${TIME_CLASS[tc] ?? tc}`;
}

export default function DashboardPage() {
  const [d, setD] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [series, setSeries] = useState<string>("");

  useEffect(() => {
    api<Dashboard>("/api/stats/dashboard")
      .then((data) => {
        setD(data);
        const first = data.current_ratings[0];
        if (first) setSeries(`${first.platform}:${first.time_class}`);
      })
      .catch((e) => setError(e.message));
  }, []);

  const history = useMemo(() => (d && series ? d.rating_history[series] ?? [] : []), [d, series]);

  if (error) return <p className="text-bad">{error}</p>;
  if (!d) return <Spinner />;

  if (d.total_games === 0) {
    return (
      <div className="space-y-6">
        <h1 className="text-xl font-semibold">Dashboard</h1>
        <Card>
          <Empty title="Zacznijmy od Twoich partii">
            Połącz konta Chess.com i Lichess w <Link href="/settings" className="underline">ustawieniach</Link> albo{" "}
            <Link href="/games/import" className="underline">zaimportuj PGN</Link>. Po synchronizacji Stockfish przeanalizuje partie w tle.
          </Empty>
        </Card>
      </div>
    );
  }

  const all = d.results.all;
  const queued = (d.analysis_queue.queued ?? 0) + (d.analysis_queue.running ?? 0);
  const colorData = [
    { name: "Białe", Wygrane: d.results.white.wins, Remisy: d.results.white.draws, Przegrane: d.results.white.losses },
    { name: "Czarne", Wygrane: d.results.black.wins, Remisy: d.results.black.draws, Przegrane: d.results.black.losses },
  ];
  const tcData = Object.entries(d.results.by_time_class)
    .filter(([k]) => k !== "None")
    .map(([k, v]) => ({ name: TIME_CLASS[k] ?? k, wynik: v.score_pct ?? 0, partie: v.games }));
  const phaseData = d.quality.errors_by_phase.map((p) => ({
    name: PHASE[p.phase],
    Niedokładności: p.inaccuracy,
    Błędy: p.mistake,
    "Poważne błędy": p.blunder,
  }));
  const minRating = history.length ? Math.min(...history.map((h) => h.rating)) : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold">Dashboard</h1>
          <p className="mt-1 text-sm text-muted">
            Cel: {d.target_rating} na każdej platformie osobno. Ranking to tylko jeden z mierników.
          </p>
        </div>
        {queued > 0 && <span className="text-xs text-muted">Stockfish: {queued} partii w kolejce analiz</span>}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ReviewCard />
        <PlanCard />
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Partie w bazie" value={d.total_games} hint={`${all.games} z Twoim kolorem`} />
        <Stat
          label="Wynik punktowy"
          value={all.score_pct !== null ? `${all.score_pct}%` : "—"}
          hint={`${all.wins} W · ${all.draws} R · ${all.losses} P`}
        />
        <Stat
          label="Średnia dokładność"
          value={d.quality.avg_accuracy !== null ? `${d.quality.avg_accuracy}%` : "—"}
          hint={d.quality.recent_accuracy !== null ? `ostatnie 20 partii: ${d.quality.recent_accuracy}%` : "po analizie partii"}
        />
        <Stat label="Przeanalizowane" value={d.quality.analysed_games} hint={queued ? `${queued} czeka` : "kolejka pusta"} />
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {d.current_ratings.slice(0, 8).map((r) => {
          const pct = Math.max(0, Math.min(100, (r.rating / d.target_rating) * 100));
          return (
            <Card key={`${r.platform}:${r.time_class}`} className="p-4">
              <div className="text-xs text-muted">{seriesLabel(`${r.platform}:${r.time_class}`)}</div>
              <div className="mt-1 flex items-baseline gap-2">
                <span className="text-2xl font-semibold tabular-nums">{r.rating}</span>
                <span className="text-xs text-muted">max {r.peak} · {r.games} partii</span>
              </div>
              <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-panel2">
                <div className="h-full rounded-full bg-accent" style={{ width: `${pct}%` }} />
              </div>
              <div className="mt-1 text-[11px] text-muted">do {d.target_rating}: {Math.max(0, d.target_rating - r.rating)} pkt</div>
            </Card>
          );
        })}
      </div>

      <Card>
        <CardHeader
          title="Ranking w drodze do 1800"
          subtitle="Jeden punkt na dzień; rankingów różnych platform nie łączymy"
          action={
            <Select value={series} onChange={(e) => setSeries(e.target.value)}>
              {Object.keys(d.rating_history).map((k) => (
                <option key={k} value={k}>
                  {seriesLabel(k)}
                </option>
              ))}
            </Select>
          }
        />
        <div className="h-72 p-4">
          {history.length < 2 ? (
            <Empty title="Za mało danych dla tego tempa" />
          ) : (
            <ResponsiveContainer>
              <LineChart data={history} margin={{ top: 10, right: 16, bottom: 0, left: -10 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="date" {...AXIS} tickFormatter={(v) => fmtDate(v)} minTickGap={40} />
                <YAxis {...AXIS} domain={[Math.floor((minRating - 50) / 100) * 100, d.target_rating + 50]} />
                <Tooltip contentStyle={TOOLTIP} labelFormatter={(v) => fmtDate(String(v))} />
                <ReferenceLine
                  y={d.target_rating}
                  stroke="hsl(152 55% 48%)"
                  strokeDasharray="4 4"
                  label={{ value: `Cel ${d.target_rating}`, fill: "hsl(152 55% 48%)", fontSize: 11, position: "insideTopRight" }}
                />
                <Line type="monotone" dataKey="rating" name="Ranking" stroke="#d4d4d4" dot={false} strokeWidth={1.5} />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Błędy według fazy gry" subtitle="Tylko Twoje ruchy w przeanalizowanych partiach" />
          <div className="h-64 p-4">
            {d.quality.analysed_games === 0 ? (
              <Empty title="Czekamy na analizę Stockfisha" />
            ) : (
              <ResponsiveContainer>
                <BarChart data={phaseData} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="name" {...AXIS} />
                  <YAxis {...AXIS} allowDecimals={false} />
                  <Tooltip contentStyle={TOOLTIP} cursor={{ fill: "hsl(222 14% 15%)" }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="Niedokładności" fill="hsl(48 95% 60%)" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Błędy" fill="hsl(28 92% 58%)" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Poważne błędy" fill="hsl(0 72% 62%)" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
          <div className="grid grid-cols-3 border-t border-border text-center text-xs">
            {d.quality.errors_by_phase.map((p) => (
              <div key={p.phase} className="p-3">
                <div className="text-muted">{PHASE[p.phase]}</div>
                <div className="mt-0.5 font-semibold tabular-nums">
                  {p.per_100_moves !== null ? `${p.per_100_moves}` : "—"}
                </div>
                <div className="text-[10px] text-muted">błędów / 100 ruchów</div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Powtarzające się problemy" subtitle="Wykryte automatycznie w Twoich ruchach" />
          {d.quality.top_tags.length === 0 ? (
            <Empty title="Brak danych">Wzorce pojawią się po przeanalizowaniu kilkunastu partii.</Empty>
          ) : (
            <ul className="divide-y divide-border">
              {d.quality.top_tags.map((t) => {
                const max = d.quality.top_tags[0].count;
                return (
                  <li key={t.tag} className="flex items-center gap-3 px-5 py-3 text-sm">
                    <span className="w-44">{TAG_LABEL[t.tag] ?? t.tag}</span>
                    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-panel2">
                      <div className="h-full bg-warn" style={{ width: `${(t.count / max) * 100}%` }} />
                    </div>
                    <span className="w-10 text-right tabular-nums text-muted">{t.count}</span>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>

        <Card>
          <CardHeader title="Wyniki białymi i czarnymi" />
          <div className="h-56 p-4">
            <ResponsiveContainer>
              <BarChart data={colorData} layout="vertical" margin={{ top: 4, right: 16, bottom: 0, left: 0 }}>
                <XAxis type="number" {...AXIS} allowDecimals={false} />
                <YAxis type="category" dataKey="name" {...AXIS} width={60} />
                <Tooltip contentStyle={TOOLTIP} cursor={{ fill: "hsl(222 14% 15%)" }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Wygrane" stackId="r" fill="hsl(152 55% 48%)" />
                <Bar dataKey="Remisy" stackId="r" fill="hsl(220 9% 50%)" />
                <Bar dataKey="Przegrane" stackId="r" fill="hsl(0 72% 62%)" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardHeader title="Wynik punktowy według tempa" subtitle="% punktów (wygrana = 1, remis = ½)" />
          <div className="h-56 p-4">
            <ResponsiveContainer>
              <BarChart data={tcData} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="name" {...AXIS} />
                <YAxis {...AXIS} domain={[0, 100]} />
                <Tooltip contentStyle={TOOLTIP} cursor={{ fill: "hsl(222 14% 15%)" }} />
                <ReferenceLine y={50} stroke="hsl(222 12% 30%)" />
                <Bar dataKey="wynik" name="Wynik %" fill="#d4d4d4" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {d.quality.accuracy_trend.length > 2 && (
        <Card>
          <CardHeader title="Jakość gry w czasie" subtitle="Średnia krocząca dokładności z 10 partii" />
          <div className="h-56 p-4">
            <ResponsiveContainer>
              <LineChart data={d.quality.accuracy_trend} margin={{ top: 4, right: 16, bottom: 0, left: -20 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="date" {...AXIS} tickFormatter={(v) => fmtDate(v)} minTickGap={40} />
                <YAxis {...AXIS} domain={[0, 100]} />
                <Tooltip contentStyle={TOOLTIP} />
                <Line type="monotone" dataKey="accuracy" name="Dokładność %" stroke="hsl(152 55% 48%)" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}
    </div>
  );
}
