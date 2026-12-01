"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button, Card, Input } from "@/components/ui";
import { api } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register" | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<{ has_users: boolean; registration_open: boolean }>("/api/auth/status")
      .then((s) => setMode(s.has_users ? "login" : "register"))
      .catch(() => setMode("login"));
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api(mode === "register" ? "/api/auth/register" : "/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      router.replace(mode === "register" ? "/settings" : "/dashboard");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm p-6">
        <div className="mb-6">
          <div className="text-lg font-semibold">♞ Chesstrainer</div>
          <p className="mt-1 text-sm text-muted">
            {mode === "register"
              ? "Pierwsze uruchomienie: utwórz swoje konto. Rejestracja zamknie się po utworzeniu pierwszego konta."
              : "Zaloguj się do swojego trenera."}
          </p>
        </div>
        <form onSubmit={submit} className="space-y-3">
          <Input type="email" placeholder="E-mail" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <Input
            type="password"
            placeholder={mode === "register" ? "Hasło (min. 10 znaków)" : "Hasło"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={mode === "register" ? 10 : undefined}
            required
          />
          {error && <p className="text-sm text-bad">{error}</p>}
          <Button type="submit" variant="primary" className="w-full" disabled={busy || mode === null}>
            {mode === "register" ? "Utwórz konto" : "Zaloguj"}
          </Button>
        </form>
      </Card>
    </main>
  );
}
