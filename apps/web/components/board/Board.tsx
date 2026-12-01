"use client";

import { Chess, type Square } from "chess.js";
import { Chessground } from "chessground";
import type { Api } from "chessground/api";
import type { Config } from "chessground/config";
import type { DrawShape } from "chessground/draw";
import type { Key } from "chessground/types";
import { useEffect, useRef } from "react";

type Props = {
  fen: string;
  orientation: "white" | "black";
  lastMove?: [string, string] | null;
  arrows?: { from: string; to: string; brush: "green" | "red" | "blue" | "yellow" }[];
  interactive?: boolean;
  onMove?: (from: string, to: string, promotion?: string) => void;
};

function legalDests(fen: string): Map<Key, Key[]> {
  const chess = new Chess(fen);
  const dests = new Map<Key, Key[]>();
  for (const m of chess.moves({ verbose: true })) {
    const list = dests.get(m.from as Key) ?? [];
    list.push(m.to as Key);
    dests.set(m.from as Key, list);
  }
  return dests;
}

export function Board({ fen, orientation, lastMove, arrows = [], interactive = true, onMove }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const cg = useRef<Api | null>(null);
  const onMoveRef = useRef(onMove);
  onMoveRef.current = onMove;

  useEffect(() => {
    if (!el.current) return;
    cg.current = Chessground(el.current, { animation: { enabled: true, duration: 180 }, coordinates: true });
    return () => cg.current?.destroy();
  }, []);

  useEffect(() => {
    const api = cg.current;
    if (!api) return;
    const chess = new Chess(fen);
    const turn = chess.turn() === "w" ? "white" : "black";
    const config: Config = {
      fen,
      orientation,
      turnColor: turn,
      check: chess.inCheck(),
      lastMove: lastMove ? (lastMove as Key[]) : undefined,
      movable: {
        free: false,
        color: interactive ? turn : undefined,
        dests: interactive ? legalDests(fen) : new Map(),
        showDests: true,
        events: {
          after: (orig, dest) => {
            const piece = chess.get(orig as Square);
            const isPromotion =
              piece?.type === "p" && ((piece.color === "w" && dest[1] === "8") || (piece.color === "b" && dest[1] === "1"));
            onMoveRef.current?.(orig, dest, isPromotion ? "q" : undefined);
          },
        },
      },
      draggable: { enabled: interactive },
      selectable: { enabled: interactive },
      drawable: {
        enabled: true,
        autoShapes: arrows.map((a): DrawShape => ({ orig: a.from as Key, dest: a.to as Key, brush: a.brush })),
      },
    };
    api.set(config);
  }, [fen, orientation, lastMove, arrows, interactive]);

  return (
    <div className="board-wrap aspect-square w-full">
      <div ref={el} className="h-full w-full" />
    </div>
  );
}
