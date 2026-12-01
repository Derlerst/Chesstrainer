"use client";

import clsx from "clsx";
import { useCallback, useEffect, useState } from "react";

import { Trainer } from "@/components/training/Trainer";
import { Card, Empty, Select, Spinner } from "@/components/ui";
import { api, type TrainingNext, type TrainingStats } from "@/lib/api";
import { THEME_LABEL } from "@/lib/labels";

const KINDS = [
  { key: "", label: "Wszystko" },
  { key: "tactics", label: "Taktyka" },
  { key: "positional", label: "Decyzje pozycyjne" },
];

export default function TrainingPage() {
  const [data, setData] = useState<TrainingNext | null>(null);
  const [stats, setStats] = useState<TrainingStats | null>(null);
  const [theme, setTheme] = useState("");
  const [kind, setKind] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (t: string, k: string) => {
    setLoading(true);
    const qs = new URLSearchParams();
    if (t) qs.set("theme", t);
    if (k) qs.set("kind", k);
    const [next, st] = await Promise.all([
      api<TrainingNext>(`/api/training/next?${qs}`),
      api<TrainingStats>("/api/training/stats"),
    ]);
    setData(next);
    setStats(st);
    setLoading(false);
  }, []);

  useEffect(() => {
    load(theme, kind).catch(() => setLoading(false));
  }, [load, theme, kind]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Trening myślenia</h1>
          <p className="mt-1 text-sm text-muted">
            Pozycje z Twoich własnych błędów. Najpierw myślisz sam, potem podpowiedź, na końcu rozwiązanie.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs text-muted">
          <div className="flex rounded-lg border border-border p-0.5">
            {KINDS.map((k) => (
              <button
                key={k.key}
                onClick={() => setKind(k.key)}
                className={clsx("rounded-md px-2.5 py-1", kind === k.key ? "bg-panel2 text-fg" : "hover:text-fg")}
              >
                {k.label}
              </button>
            ))}
          </div>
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
        <Trainer key={data.position.id} data={data} onNext={() => load(theme, kind)} />
      )}
    </div>
  );
}