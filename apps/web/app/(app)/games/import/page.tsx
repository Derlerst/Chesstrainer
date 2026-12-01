"use client";

import Link from "next/link";
import { useState } from "react";

import { Button, Card, CardHeader, Input, Spinner } from "@/components/ui";
import { api } from "@/lib/api";

type Result = { total: number; inserted: number; duplicates: number; invalid: number; errors: { game: number; file: string; error: string }[] };

export default function ImportPage() {
  const [files, setFiles] = useState<FileList | null>(null);
  const [text, setText] = useState("");
  const [myName, setMyName] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setResult(null);
    const form = new FormData();
    for (const f of Array.from(files ?? [])) form.append("files", f);
    if (text.trim()) form.append("text", text);
    if (myName.trim()) form.append("my_name", myName.trim());
    try {
      setResult(await api<Result>("/api/imports", { method: "POST", body: form }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Import PGN</h1>
        <p className="mt-1 text-sm text-muted">
          Wiele plików naraz albo wklejony tekst. Duplikaty (także partie już pobrane z platform) są pomijane.
        </p>
      </div>
      <Card>
        <CardHeader title="Dane do importu" />
        <form onSubmit={submit} className="space-y-4 p-5">
          <div>
            <label className="mb-1 block text-xs text-muted">Pliki .pgn</label>
            <input type="file" accept=".pgn,text/plain" multiple onChange={(e) => setFiles(e.target.files)} className="text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-muted">lub wklej PGN</label>
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={8}
              className="w-full rounded-lg border border-border bg-bg p-3 font-mono text-xs outline-none focus:border-accent"
              placeholder={'[Event "..."]\n[White "..."]\n...\n1. e4 e5 2. Nf3 ...'}
            />
          </div>
          <div className="max-w-xs">
            <label className="mb-1 block text-xs text-muted">Twoja nazwa w tych partiach (jeśli inna niż konta platform)</label>
            <Input value={myName} onChange={(e) => setMyName(e.target.value)} placeholder="np. Alex" />
          </div>
          <Button type="submit" variant="primary" disabled={busy || (!files?.length && !text.trim())}>
            {busy ? <Spinner /> : "Importuj"}
          </Button>
          {error && <p className="text-sm text-bad">{error}</p>}
        </form>
      </Card>
      {result && (
        <Card className="p-5 text-sm">
          <div className="flex flex-wrap gap-6 tabular-nums">
            <span>Partii w danych: <b>{result.total}</b></span>
            <span className="text-good">Dodane: <b>{result.inserted}</b></span>
            <span className="text-muted">Duplikaty: <b>{result.duplicates}</b></span>
            <span className="text-bad">Błędne: <b>{result.invalid}</b></span>
          </div>
          {result.errors.length > 0 && (
            <ul className="mt-3 space-y-1 text-xs text-muted">
              {result.errors.map((e, i) => (
                <li key={i}>
                  {e.file}, partia {e.game}: <span className="text-bad">{e.error}</span>
                </li>
              ))}
            </ul>
          )}
          <Link href="/games" className="mt-4 inline-block text-sm underline">
            Przejdź do partii →
          </Link>
        </Card>
      )}
    </div>
  );
}
