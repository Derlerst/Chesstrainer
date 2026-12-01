"use client";

import clsx from "clsx";
import { KeyRound, RefreshCw, Sparkles } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { CoachText } from "@/components/coach/CoachText";
import { Badge, Button, Card, CardHeader, Empty, Spinner } from "@/components/ui";
import { api, ApiError, type CoachStatus, type Diagnosis, type TrainingStats } from "@/lib/api";
import { ERROR_TYPE_LABEL, fmtDateTime, THEME_LABEL, VERDICT_LABEL } from "@/lib/labels";

const VERDICT_TONE: Record<string, string> = {
  confirmed: "border-bad/40 text-bad",
  partly: "border-warn/40 text-warn",
  not_confirmed: "border-good/40 text-good",
  insufficient_data: "text-muted",
};

export default function CoachPage() {
  const [status, setStatus] = useState<CoachStatus | null>(null);
  const [diag, setDiag] = useState<Diagnosis | null>(null);
  const [stats, setStats] = useState<TrainingStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api<CoachStatus>("/api/coach/status"),
      api<Diagnosis | null>("/api/coach/diagnosis"),
      api<TrainingStats>("/api/training/stats"),
    ])
      .then(([s, d, t]) => {
        setStatus(s);
        setDiag(d);
        setStats(t);
      })
      .finally(() => setLoading(false));
  }, []);

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      setDiag(await api<Diagnosis>("/api/coach/diagnosis", { method: "POST" }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Nie udało się wygenerować diagnozy");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <div className="flex justify-center py-20">
        <Spinner />
      </div>
    );
  }

  const d = diag?.content;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Mój trener AI</h1>
          <p className="mt-1 text-sm text-muted">
            Diagnoza na podstawie Twoich partii i treningu. Ruchy i oceny pochodzą wyłącznie ze Stockfisha.
          </p>
        </div>
        {status?.configured && (
          <Button variant="primary" onClick={generate} disabled={busy}>
            {busy ? <Spinner /> : diag ? <RefreshCw className="h-4 w-4" /> : <Sparkles className="h-4 w-4" />}
            {diag ? "Odśwież diagnozę" : "Postaw diagnozę"}
          </Button>
        )}
      </div>

      {status && !status.configured && (
        <Card className="flex gap-4 border-warn/40 p-5 text-sm">
          <KeyRound className="mt-0.5 h-5 w-5 shrink-0 text-warn" />
          <div className="space-y-1">
            <div className="font-medium">Trener AI czeka na klucz Anthropic</div>
            <p className="text-muted">
              Dopisz <code className="rounded bg-panel2 px-1">ANTHROPIC_API_KEY=…</code> do pliku <code>.env</code> na serwerze
              i zrestartuj usługę api (<code>docker compose up -d api</code>). Klucz nigdy nie trafia do przeglądarki.
              Trening, podpowiedzi i analiza silnikiem działają bez klucza.
            </p>
          </div>
        </Card>
      )}

      {busy && <p className="text-sm text-muted">Trener przegląda statystyki i kluczowe momenty… to trwa zwykle do minuty.</p>}
      {error && <p className="text-sm text-bad">{error}</p>}

      {d ? (
        <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
          <div className="space-y-6">
            <Card className="p-5">
              <div className="text-xs text-muted">Podsumowanie · {fmtDateTime(diag!.created_at)}</div>
              <p className="mt-2 text-sm leading-relaxed">
                <CoachText text={d.summary} />
              </p>
              <div className="mt-4 rounded-lg border border-bad/30 bg-bad/5 p-4">
                <div className="text-xs text-muted">Największa słabość</div>
                <div className="mt-1 font-semibold">{d.biggest_weakness.area}</div>
                <CoachText text={d.biggest_weakness.evidence} className="mt-1 block text-sm" />
              </div>
            </Card>

            <Card>
              <CardHeader title="Trzy najważniejsze błędy" />
              <ol className="divide-y divide-border">
                {d.top_errors.map((e, i) => (
                  <li key={i} className="flex gap-4 px-5 py-4 text-sm">
                    <span className="text-lg font-semibold text-muted">{i + 1}</span>
                    <div className="space-y-1">
                      <div className="font-medium">{e.title}</div>
                      <CoachText text={e.evidence} className="block text-muted" />
                      {e.game_ref && (
                        <Link href={`/games/${e.game_ref.split(":")[0]}`} className="text-xs text-accent hover:underline">
                          Zobacz w partii (ruch {Math.ceil(Number(e.game_ref.split(":")[1]) / 2)})
                        </Link>
                      )}
                    </div>
                  </li>
                ))}
              </ol>
            </Card>

            <Card>
              <CardHeader title="Co trenować teraz" subtitle="Więcej czasu na najsłabsze obszary" />
              <div className="space-y-4 p-5 text-sm">
                {d.next_focus.map((f, i) => (
                  <div key={i}>
                    <div className="flex items-center justify-between gap-3">
                      <span className="font-medium">{f.area}</span>
                      <span className="tabular-nums text-muted">{f.share_pct}%</span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-panel2">
                      <div className="h-full rounded-full bg-accent" style={{ width: `${Math.min(100, f.share_pct)}%` }} />
                    </div>
                    <CoachText text={f.why} className="mt-1.5 block text-muted" />
                    <p className="mt-1">
                      <span className="text-xs text-muted">Ćwiczenie: </span>
                      <CoachText text={f.exercise} />
                    </p>
                  </div>
                ))}
                <Link href="/training" className="inline-block text-accent hover:underline">
                  Przejdź do treningu
                </Link>
              </div>
            </Card>
          </div>

          <div className="space-y-6">
            <Card>
              <CardHeader title="Twoja samoocena vs dane" subtitle="Problemy z profilu sprawdzone na partiach" />
              <ul className="divide-y divide-border">
                {d.self_assessment.map((s, i) => (
                  <li key={i} className="space-y-1.5 px-5 py-3 text-sm">
                    <div className="flex items-start justify-between gap-3">
                      <span>{s.claim}</span>
                      <Badge className={clsx("shrink-0", VERDICT_TONE[s.verdict])}>{VERDICT_LABEL[s.verdict] ?? s.verdict}</Badge>
                    </div>
                    <CoachText text={s.evidence} className="block text-xs text-muted" />
                  </li>
                ))}
              </ul>
            </Card>
            <Card>
              <CardHeader title="Powtarzające się schematy" />
              <ul className="list-disc space-y-1.5 py-4 pl-9 pr-5 text-sm">
                {d.patterns.map((p, i) => (
                  <li key={i}>
                    <CoachText text={p} />
                  </li>
                ))}
              </ul>
            </Card>
            <TrainingStatsCard stats={stats} />
          </div>
        </div>
      ) : (
        <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
          <Card>
            <Empty title="Brak diagnozy">
              {status?.configured
                ? "Kliknij „Postaw diagnozę”. Potrzebne są co najmniej 3 przeanalizowane partie."
                : "Diagnoza pojawi się po dodaniu klucza Anthropic."}
            </Empty>
          </Card>
          <TrainingStatsCard stats={stats} />
        </div>
      )}
    </div>
  );
}

function TrainingStatsCard({ stats }: { stats: TrainingStats | null }) {
  if (!stats) return null;
  const themes = Object.entries(stats.themes).sort((a, b) => b[1].attempts - a[1].attempts);
  const errors = Object.entries(stats.error_types);
  return (
    <Card>
      <CardHeader
        title="Trening"
        subtitle={`${stats.solved}/${stats.attempts} rozwiązanych · poziom ${stats.level}/5 · ${stats.positions} pozycji`}
      />
      <div className="space-y-4 p-5 text-sm">
        {themes.length === 0 ? (
          <p className="text-xs text-muted">Jeszcze nie trenowałeś. Statystyki motywów pojawią się po pierwszych próbach.</p>
        ) : (
          <table className="w-full text-xs">
            <thead className="text-muted">
              <tr>
                <th className="pb-1 text-left font-normal">Motyw</th>
                <th className="pb-1 text-right font-normal">Próby</th>
                <th className="pb-1 text-right font-normal">Skuteczność</th>
                <th className="pb-1 text-right font-normal">Śr. czas</th>
              </tr>
            </thead>
            <tbody>
              {themes.map(([t, v]) => (
                <tr key={t} className="border-t border-border">
                  <td className="py-1.5">{THEME_LABEL[t] ?? t}</td>
                  <td className="py-1.5 text-right tabular-nums">{v.attempts}</td>
                  <td className="py-1.5 text-right tabular-nums">{v.success_pct ?? "—"}%</td>
                  <td className="py-1.5 text-right tabular-nums">{v.avg_time_s ? `${v.avg_time_s}s` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {errors.length > 0 && (
          <div>
            <div className="text-xs text-muted">Najczęstsze błędy w treningu</div>
            <ul className="mt-1 space-y-0.5">
              {errors.map(([e, n]) => (
                <li key={e} className="flex justify-between">
                  <span>{ERROR_TYPE_LABEL[e] ?? e}</span>
                  <span className="tabular-nums text-muted">{n}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Card>
  );
}
