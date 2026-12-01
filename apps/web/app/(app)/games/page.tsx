"use client";

import clsx from "clsx";
import { Upload } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Badge, Button, Card, Empty, Input, Select, Spinner } from "@/components/ui";
import { api, type GamePage } from "@/lib/api";
import { fmtDate, PLATFORM, RESULT_LABEL, TIME_CLASS } from "@/lib/labels";

const FILTERS = ["source", "time_class", "color", "result", "analysed", "q", "page"] as const;

function GamesInner() {
  const router = useRouter();
  const params = useSearchParams();
  const [data, setData] = useState<GamePage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState(params.get("q") ?? "");

  useEffect(() => {
    const qs = new URLSearchParams();
    for (const f of FILTERS) {
      const v = params.get(f);
      if (v) qs.set(f, v);
    }
    setData(null);
    api<GamePage>(`/api/games?${qs}`).then(setData).catch((e) => setError(e.message));
  }, [params]);

  function setFilter(key: string, value: string) {
    const next = new URLSearchParams(params.toString());
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    router.push(`/games?${next}`);
  }

  const page = Number(params.get("page") ?? 1);
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Moje partie</h1>
          <p className="mt-1 text-sm text-muted">{data ? `${data.total} partii` : "Wczytywanie…"}</p>
        </div>
        <Link href="/games/import">
          <Button variant="primary">
            <Upload className="h-4 w-4" /> Importuj PGN
          </Button>
        </Link>
      </div>

      <Card className="flex flex-wrap gap-2 p-3">
        <Select value={params.get("source") ?? ""} onChange={(e) => setFilter("source", e.target.value)}>
          <option value="">Wszystkie źródła</option>
          <option value="chesscom">Chess.com</option>
          <option value="lichess">Lichess</option>
          <option value="pgn_import">Import PGN</option>
        </Select>
        <Select value={params.get("time_class") ?? ""} onChange={(e) => setFilter("time_class", e.target.value)}>
          <option value="">Każde tempo</option>
          {Object.entries(TIME_CLASS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </Select>
        <Select value={params.get("color") ?? ""} onChange={(e) => setFilter("color", e.target.value)}>
          <option value="">Oba kolory</option>
          <option value="white">Białe</option>
          <option value="black">Czarne</option>
        </Select>
        <Select value={params.get("result") ?? ""} onChange={(e) => setFilter("result", e.target.value)}>
          <option value="">Każdy wynik</option>
          <option value="win">Wygrane</option>
          <option value="draw">Remisy</option>
          <option value="loss">Przegrane</option>
        </Select>
        <Select value={params.get("analysed") ?? ""} onChange={(e) => setFilter("analysed", e.target.value)}>
          <option value="">Analiza: wszystkie</option>
          <option value="true">Przeanalizowane</option>
          <option value="false">Czekające</option>
        </Select>
        <form
          className="flex min-w-48 flex-1"
          onSubmit={(e) => {
            e.preventDefault();
            setFilter("q", q);
          }}
        >
          <Input placeholder="Przeciwnik lub debiut…" value={q} onChange={(e) => setQ(e.target.value)} />
        </form>
      </Card>

      <Card className="overflow-hidden">
        {error && <p className="p-5 text-sm text-bad">{error}</p>}
        {!data ? (
          <div className="p-6">
            <Spinner />
          </div>
        ) : data.items.length === 0 ? (
          <Empty title="Brak partii">
            Połącz konto w <Link className="underline" href="/settings">ustawieniach</Link> albo zaimportuj plik PGN.
          </Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-border text-left text-xs text-muted">
                <tr>
                  <th className="px-4 py-2.5 font-normal">Data</th>
                  <th className="px-2 font-normal">Źródło</th>
                  <th className="px-2 font-normal">Tempo</th>
                  <th className="px-2 font-normal">Przeciwnik</th>
                  <th className="px-2 font-normal">Wynik</th>
                  <th className="px-2 font-normal">Debiut</th>
                  <th className="px-2 text-right font-normal">Dokładność</th>
                  <th className="px-4 text-right font-normal">Błędy</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((g) => (
                  <tr
                    key={g.id}
                    onClick={() => router.push(`/games/${g.id}`)}
                    className="cursor-pointer border-b border-border/60 transition-colors last:border-0 hover:bg-panel2"
                  >
                    <td className="whitespace-nowrap px-4 py-2.5 text-muted">{fmtDate(g.played_at)}</td>
                    <td className="px-2">
                      <Badge>{PLATFORM[g.source]}</Badge>
                    </td>
                    <td className="px-2 text-muted">{g.time_class ? TIME_CLASS[g.time_class] ?? g.time_class : "—"}</td>
                    <td className="px-2">
                      <span className="mr-1.5 inline-block h-2.5 w-2.5 rounded-sm border border-border align-middle"
                        style={{ background: g.user_color === "white" ? "#e5e5e5" : g.user_color === "black" ? "#222" : "transparent" }} />
                      {g.opponent_name ?? "?"} <span className="text-muted tabular-nums">{g.opponent_rating ?? ""}</span>
                    </td>
                    <td className="px-2">
                      <span
                        className={clsx(
                          g.user_result === "win" && "text-good",
                          g.user_result === "loss" && "text-bad",
                          g.user_result === "draw" && "text-muted",
                        )}
                      >
                        {g.user_result ? RESULT_LABEL[g.user_result] : g.result}
                      </span>
                    </td>
                    <td className="max-w-56 truncate px-2 text-muted">{g.opening_name ?? g.eco ?? "—"}</td>
                    <td className="px-2 text-right tabular-nums">
                      {g.accuracy !== null ? (
                        `${g.accuracy.toFixed(1)}%`
                      ) : (
                        <span className="text-xs text-muted">{g.analysis_status === "running" ? "analiza…" : "w kolejce"}</span>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 text-right tabular-nums">
                      {g.blunders !== null ? (
                        <>
                          <span className="cls-blunder">{g.blunders}??</span>{" "}
                          <span className="cls-mistake">{g.mistakes}?</span>
                        </>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {data && pages > 1 && (
        <div className="flex items-center justify-center gap-2 text-sm">
          <Button size="sm" disabled={page <= 1} onClick={() => setFilter("page", String(page - 1))}>
            Poprzednia
          </Button>
          <span className="text-muted tabular-nums">
            {page} / {pages}
          </span>
          <Button size="sm" disabled={page >= pages} onClick={() => setFilter("page", String(page + 1))}>
            Następna
          </Button>
        </div>
      )}
    </div>
  );
}

export default function GamesPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <GamesInner />
    </Suspense>
  );
}
