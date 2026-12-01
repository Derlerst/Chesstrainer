"use client";

import { RefreshCw, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";

import { Badge, Button, Spinner } from "@/components/ui";
import { api, ApiError, type Explanation as Exp } from "@/lib/api";

import { CoachText } from "./CoachText";

const TYPE_LABEL = { tactical: "Błąd taktyczny", strategic: "Błąd strategiczny", mixed: "Taktyka i strategia" };
const STEP_LABEL: Record<number, string> = {
  1: "Co grozi przeciwnik?",
  2: "Czy mój król jest bezpieczny?",
  3: "Szachy, bicia, groźby",
  4: "Ruchy kandydaci",
  5: "Odpowiedź przeciwnika",
  6: "Wybór wariantu",
  7: "Czy nic nie wisi?",
};

export function Explanation({ gameId, ply }: { gameId: string; ply: number }) {
  const [exp, setExp] = useState<Exp | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setExp(null);
    setError(null);
    api<Exp | null>(`/api/coach/explain/${gameId}/${ply}`)
      .then(setExp)
      .catch(() => undefined);
  }, [gameId, ply]);

  async function generate(refresh = false) {
    setLoading(true);
    setError(null);
    try {
      setExp(await api<Exp>(`/api/coach/explain/${gameId}/${ply}${refresh ? "?refresh=true" : ""}`, { method: "POST" }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Nie udało się pobrać wyjaśnienia");
    } finally {
      setLoading(false);
    }
  }

  if (!exp) {
    return (
      <div className="rounded-lg border border-border bg-bg p-3">
        <div className="flex items-center justify-between gap-3">
          <p className="text-xs text-muted">Najpierw sam spróbuj zrozumieć błąd na szachownicy. Potem poproś trenera.</p>
          <Button size="sm" onClick={() => generate()} disabled={loading}>
            {loading ? <Spinner /> : <Sparkles className="h-3.5 w-3.5" />}
            Wyjaśnij
          </Button>
        </div>
        {loading && <p className="mt-2 text-xs text-muted">Trener analizuje dane silnika… to trwa zwykle 10–40 s.</p>}
        {error && <p className="mt-2 text-xs text-bad">{error}</p>}
      </div>
    );
  }

  return (
    <div className="space-y-3 rounded-lg border border-accent/30 bg-accent/5 p-4">
      <div className="flex items-center justify-between gap-2">
        <Badge className="border-accent/40 text-accent">{TYPE_LABEL[exp.error_type]}</Badge>
        <button
          onClick={() => generate(true)}
          disabled={loading}
          className="text-muted hover:text-fg"
          title="Wygeneruj ponownie"
          aria-label="Wygeneruj ponownie"
        >
          {loading ? <Spinner /> : <RefreshCw className="h-3.5 w-3.5" />}
        </button>
      </div>
      <p className="font-medium">
        <CoachText text={exp.headline} />
      </p>
      <Section title="Dlaczego to błąd" text={exp.why_wrong} />
      <Section title="Co było do zrobienia" text={exp.what_was_missed} />
      {exp.thinking_steps.length > 0 && (
        <div>
          <div className="text-xs text-muted">Gdzie zawiódł proces myślenia</div>
          <ul className="mt-1 space-y-1.5">
            {exp.thinking_steps.map((s, i) => (
              <li key={i} className="flex gap-2">
                <span className="mt-0.5 shrink-0 rounded bg-panel2 px-1.5 text-[11px] text-muted">
                  {s.step}. {STEP_LABEL[s.step] ?? ""}
                </span>
                <CoachText text={s.comment} />
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="rounded-md border border-border bg-bg p-3">
        <div className="text-xs text-muted">Lekcja</div>
        <CoachText text={exp.lesson} className="mt-1 block font-medium" />
      </div>
      {error && <p className="text-xs text-bad">{error}</p>}
    </div>
  );
}

function Section({ title, text }: { title: string; text: string }) {
  if (!text) return null;
  return (
    <div>
      <div className="text-xs text-muted">{title}</div>
      <CoachText text={text} className="mt-0.5 block" />
    </div>
  );
}
