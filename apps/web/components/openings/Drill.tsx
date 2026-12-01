"use client";

import { Chess } from "chess.js";
import { CheckCircle2, RotateCcw } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { Board } from "@/components/board/Board";
import { Fig, SanLine } from "@/components/coach/CoachText";
import { Badge, Button, Card, CardHeader } from "@/components/ui";
import { api, type RepertoireLine } from "@/lib/api";
import { fmtDate } from "@/lib/labels";

const KIND_LABEL = { main: "Główna linia", sideline: "Boczna linia", trap: "Pułapka" };

export function Drill({ line, onNext }: { line: RepertoireLine; onNext: () => void }) {
  const fens = useMemo(() => {
    const chess = new Chess();
    const out = [chess.fen()];
    for (const uci of line.moves_uci) {
      chess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
      out.push(chess.fen());
    }
    return out;
  }, [line.moves_uci]);
  const myParity = line.color === "white" ? 0 : 1; // indeks ruchu (0 = 1. ruch białych) należący do mnie
  const [i, setI] = useState(0);
  const [mistakes, setMistakes] = useState(0);
  const [firstMistake, setFirstMistake] = useState<number | null>(null);
  const [triesHere, setTriesHere] = useState(0);
  const [message, setMessage] = useState<{ tone: "bad" | "info"; text: React.ReactNode } | null>(null);
  const [boardKey, setBoardKey] = useState(0);
  const [result, setResult] = useState<{ next_review: string | null } | null>(null);
  const started = useRef(Date.now());
  const done = i >= line.moves_uci.length;
  const myTurn = !done && i % 2 === myParity;

  // ruchy przeciwnika grają się same
  useEffect(() => {
    if (done || myTurn) return;
    const t = setTimeout(() => setI((x) => x + 1), 450);
    return () => clearTimeout(t);
  }, [i, done, myTurn]);

  useEffect(() => {
    if (!done || result) return;
    api<{ next_review: string | null }>(`/api/openings/lines/${line.id}/result`, {
      method: "POST",
      body: JSON.stringify({ mistakes, mistake_ply: firstMistake, time_ms: Date.now() - started.current }),
    })
      .then(setResult)
      .catch(() => setResult({ next_review: null }));
  }, [done, result, line.id, mistakes, firstMistake]);

  function onMove(from: string, to: string, promotion?: string) {
    const uci = from + to + (promotion ?? "");
    const expected = line.moves_uci[i];
    if (uci === expected || (promotion && uci.slice(0, 4) === expected.slice(0, 4))) {
      setI(i + 1);
      setTriesHere(0);
      setMessage(null);
      return;
    }
    setMistakes((m) => m + 1);
    setFirstMistake((f) => f ?? i + 1);
    setBoardKey((k) => k + 1);
    if (triesHere >= 1) {
      setMessage({ tone: "info", text: <>W repertuarze gramy <Fig san={line.moves_san[i]} />. Zapamiętaj i graj dalej.</> });
      setTriesHere(0);
      setTimeout(() => {
        setI((x) => x + 1);
        setBoardKey((k) => k + 1);
      }, 1400);
    } else {
      setTriesHere(1);
      setMessage({ tone: "bad", text: "To nie jest ruch z Twojego repertuaru. Spróbuj jeszcze raz." });
    }
  }

  function restart() {
    setI(0);
    setMistakes(0);
    setFirstMistake(null);
    setTriesHere(0);
    setMessage(null);
    setResult(null);
    started.current = Date.now();
    setBoardKey((k) => k + 1);
  }

  const last = i > 0 ? line.moves_uci[i - 1] : null;
  const hintArrow =
    message?.tone === "info" && !done
      ? [{ from: line.moves_uci[i].slice(0, 2), to: line.moves_uci[i].slice(2, 4), brush: "green" as const }]
      : [];

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,520px)_1fr]">
      <Board
        key={boardKey}
        fen={fens[Math.min(i, fens.length - 1)]}
        orientation={line.color}
        lastMove={last ? [last.slice(0, 2), last.slice(2, 4)] : null}
        arrows={hintArrow}
        interactive={myTurn && message?.tone !== "info"}
        onMove={onMove}
      />
      <Card>
        <CardHeader
          title={line.name}
          subtitle={`Grasz ${line.color === "white" ? "białymi" : "czarnymi"}. Ruchy przeciwnika wykonują się same.`}
          action={<Badge>{KIND_LABEL[line.kind]}</Badge>}
        />
        <div className="space-y-4 p-5 text-sm">
          {line.priority_reason && (
            <p className="rounded-lg border border-warn/40 bg-warn/5 p-3 text-xs">{line.priority_reason}</p>
          )}
          <div className="flex items-center gap-4 text-xs text-muted">
            <span>
              Ruch {Math.min(i + 1, line.moves_uci.length)}/{line.moves_uci.length}
            </span>
            <span>Błędy: {mistakes}</span>
          </div>
          <div className="min-h-[3rem] leading-7">
            <SanLine sans={line.moves_san.slice(0, i)} startFen={fens[0]} />
          </div>
          {!done && myTurn && !message && <p className="text-muted">Twój ruch. Zagraj ruch z repertuaru.</p>}
          {message && (
            <p className={message.tone === "bad" ? "text-bad" : "rounded-lg border border-accent/40 bg-accent/5 p-3"}>
              {message.text}
            </p>
          )}
          {done && (
            <div className="space-y-3 border-t border-border pt-4">
              <div className="flex items-center gap-2 font-medium">
                <CheckCircle2 className={mistakes === 0 ? "h-5 w-5 text-good" : "h-5 w-5 text-warn"} />
                {mistakes === 0 ? "Bez błędu." : `Linia przerobiona z ${mistakes} błędami.`}
              </div>
              {line.comment && <p className="text-muted">{line.comment}</p>}
              {result && <p className="text-xs text-muted">Następna powtórka: {fmtDate(result.next_review)}</p>}
              <div className="flex gap-2">
                <Button variant="primary" onClick={onNext}>
                  Następna linia
                </Button>
                <Button onClick={restart}>
                  <RotateCcw className="h-4 w-4" />
                  Jeszcze raz
                </Button>
              </div>
            </div>
          )}
        </div>
      </Card>
    </div>
  );
}
