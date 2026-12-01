"use client";

import { useCallback, useEffect, useState } from "react";

import { Trainer } from "@/components/training/Trainer";
import { Card, CardHeader, Empty, Spinner } from "@/components/ui";
import { api, type TrainingNext } from "@/lib/api";

type Principle = { key: string; title: string; rule: string; question: string };

export default function MiddlegamePage() {
  const [principles, setPrinciples] = useState<Principle[]>([]);
  const [data, setData] = useState<TrainingNext | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setData(await api<TrainingNext>("/api/training/next?phase=middlegame&kind=positional"));
    setLoading(false);
  }, []);

  useEffect(() => {
    api<Principle[]>("/api/middlegame/principles").then(setPrinciples).catch(() => undefined);
    load().catch(() => setLoading(false));
  }, [load]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Gra środkowa</h1>
        <p className="mt-1 text-sm text-muted">
          Dziesięć zasad i pozycje z Twoich partii, w których błąd był pozycyjny, nie taktyczny. W każdej pozycji
          najpierw ocena i plan, dopiero potem ruch.
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {principles.map((p, i) => (
          <Card key={p.key} className="p-4">
            <div className="text-xs text-muted">{i + 1}</div>
            <div className="mt-1 text-sm font-medium">{p.title}</div>
            <p className="mt-2 text-xs leading-5 text-muted">{p.rule}</p>
            <p className="mt-2 text-xs leading-5 text-accent">{p.question}</p>
          </Card>
        ))}
      </div>

      <div>
        <h2 className="mb-3 text-sm font-medium">Ćwiczenie: decyzja pozycyjna z Twojej partii</h2>
        {loading ? (
          <div className="flex justify-center py-16">
            <Spinner />
          </div>
        ) : !data?.position ? (
          <Card>
            <CardHeader title="Brak pozycji do powtórki" />
            <Empty title="Na dziś nic w grze środkowej">
              Pozycje powstają z Twoich błędów pozycyjnych w grze środkowej po analizie partii. Zagraj kilka partii albo
              wróć jutro.
            </Empty>
          </Card>
        ) : (
          <Trainer key={data.position.id} data={data} onNext={() => load()} />
        )}
      </div>
    </div>
  );
}
