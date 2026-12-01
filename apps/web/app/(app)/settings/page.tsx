"use client";

import { RefreshCw, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Badge, Button, Card, CardHeader, Empty, Input, Select, Spinner } from "@/components/ui";
import { api, type Account, type SyncRun } from "@/lib/api";
import { fmtDateTime, PLATFORM, TIME_CLASS } from "@/lib/labels";

function RunStatus({ run }: { run: SyncRun | null }) {
  if (!run) return <span className="text-muted">brak</span>;
  if (run.status === "running") return <span className="text-warn">w toku…</span>;
  if (run.status === "error") return <span className="text-bad">błąd</span>;
  return <span className="text-good">OK</span>;
}

export default function SettingsPage() {
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [platform, setPlatform] = useState<"chesscom" | "lichess">("chesscom");
  const [username, setUsername] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<Record<string, SyncRun[]>>({});

  const load = useCallback(() => api<Account[]>("/api/accounts").then(setAccounts).catch((e) => setError(e.message)), []);

  useEffect(() => {
    load();
  }, [load]);

  const active = accounts?.some((a) => a.sync_pending || a.last_run?.status === "running");
  useEffect(() => {
    if (!active) return;
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [active, load]);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/api/accounts", { method: "POST", body: JSON.stringify({ platform, username: username.trim() }) });
      setUsername("");
      await load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function sync(id: string) {
    await api(`/api/accounts/${id}/sync`, { method: "POST" });
    load();
  }

  async function toggleAuto(a: Account) {
    await api(`/api/accounts/${a.id}`, { method: "PATCH", body: JSON.stringify({ auto_sync: !a.auto_sync }) });
    load();
  }

  async function remove(a: Account) {
    if (!window.confirm(`Odłączyć konto ${a.username}? Pobrane partie zostaną w bazie.`)) return;
    await api(`/api/accounts/${a.id}`, { method: "DELETE" });
    load();
  }

  async function showHistory(id: string) {
    if (history[id]) {
      setHistory(({ [id]: _, ...rest }) => rest);
      return;
    }
    const runs = await api<SyncRun[]>(`/api/accounts/${id}/runs`);
    setHistory((h) => ({ ...h, [id]: runs }));
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Ustawienia i integracje</h1>
        <p className="mt-1 text-sm text-muted">
          Partie pobieramy z publicznych API, bez haseł do platform. Rankingi Chess.com i Lichess są liczone osobno.
        </p>
      </div>

      <Card>
        <CardHeader title="Połącz konto" subtitle="Twoje konta: Chess.com „De4lesrt”, Lichess „Derlesrt” (sprawdzimy, czy istnieją)" />
        <form onSubmit={add} className="flex flex-col gap-3 p-5 sm:flex-row">
          <Select value={platform} onChange={(e) => setPlatform(e.target.value as "chesscom" | "lichess")}>
            <option value="chesscom">Chess.com</option>
            <option value="lichess">Lichess</option>
          </Select>
          <Input
            placeholder={platform === "chesscom" ? "np. De4lesrt" : "np. Derlesrt"}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
            pattern="[A-Za-z0-9_\-]+"
          />
          <Button type="submit" variant="primary" disabled={busy}>
            {busy ? <Spinner /> : "Dodaj i synchronizuj"}
          </Button>
        </form>
        {error && <p className="px-5 pb-4 text-sm text-bad">{error}</p>}
      </Card>

      <Card>
        <CardHeader
          title="Połączone konta"
          subtitle="Automatyczna synchronizacja: Chess.com co 6 h (dane odświeżają się max. raz na dobę), Lichess co godzinę"
        />
        {accounts === null ? (
          <div className="p-6">
            <Spinner />
          </div>
        ) : accounts.length === 0 ? (
          <Empty title="Brak połączonych kont">Dodaj konto powyżej, a pierwsza synchronizacja pobierze całą historię.</Empty>
        ) : (
          <ul className="divide-y divide-border">
            {accounts.map((a) => (
              <li key={a.id} className="p-5">
                <div className="flex flex-wrap items-center gap-3">
                  <Badge>{PLATFORM[a.platform]}</Badge>
                  <span className="font-medium">{a.username}</span>
                  <span className="text-sm text-muted">{a.game_count} partii</span>
                  <div className="flex flex-wrap gap-1.5">
                    {Object.entries(a.ratings).map(([tc, r]) => (
                      <Badge key={tc} className="tabular-nums">
                        {TIME_CLASS[tc] ?? tc}: {r}
                      </Badge>
                    ))}
                  </div>
                  <div className="ml-auto flex items-center gap-2">
                    <label className="flex items-center gap-1.5 text-xs text-muted">
                      <input type="checkbox" checked={a.auto_sync} onChange={() => toggleAuto(a)} /> auto
                    </label>
                    <Button size="sm" onClick={() => sync(a.id)} disabled={a.sync_pending || a.last_run?.status === "running"}>
                      <RefreshCw className={a.sync_pending || a.last_run?.status === "running" ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} />
                      {a.sync_pending ? "W kolejce" : "Synchronizuj"}
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => remove(a)} aria-label="Odłącz">
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
                  <span>Ostatnia synchronizacja: {fmtDateTime(a.last_synced_at)}</span>
                  <span>
                    Status: <RunStatus run={a.last_run} />
                    {a.last_run && a.last_run.status !== "running" && ` (+${a.last_run.inserted} nowych)`}
                  </span>
                  <button className="underline hover:text-fg" onClick={() => showHistory(a.id)}>
                    {history[a.id] ? "Ukryj historię" : "Historia synchronizacji"}
                  </button>
                </div>
                {a.last_run?.status === "error" && <p className="mt-2 text-xs text-bad">{a.last_run.error}</p>}
                {history[a.id] && (
                  <table className="mt-3 w-full text-xs">
                    <thead className="text-left text-muted">
                      <tr>
                        <th className="py-1 font-normal">Start</th>
                        <th className="font-normal">Tryb</th>
                        <th className="font-normal">Status</th>
                        <th className="font-normal">Pobrane</th>
                        <th className="font-normal">Nowe</th>
                        <th className="font-normal">Duplikaty</th>
                        <th className="font-normal">Pominięte</th>
                        <th className="font-normal">Błąd</th>
                      </tr>
                    </thead>
                    <tbody className="tabular-nums">
                      {history[a.id].map((r) => (
                        <tr key={r.id} className="border-t border-border">
                          <td className="py-1">{fmtDateTime(r.started_at)}</td>
                          <td>{r.trigger}</td>
                          <td>
                            <RunStatus run={r} />
                          </td>
                          <td>{r.fetched}</td>
                          <td>{r.inserted}</td>
                          <td>{r.duplicates}</td>
                          <td>{r.skipped}</td>
                          <td className="max-w-xs truncate text-bad">{r.error}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
