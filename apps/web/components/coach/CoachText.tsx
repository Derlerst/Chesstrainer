import { Fragment } from "react";

const FIGURINE: Record<string, string> = { K: "♔", Q: "♕", R: "♖", B: "♗", N: "♘" };

/** SAN z figurką zamiast angielskiej litery (Nf3 -> ♘f3): czytelne niezależnie od języka. */
export function figurine(san: string): string {
  const first = san[0];
  return FIGURINE[first] ? FIGURINE[first] + san.slice(1) : san;
}

/** Ruch z powiększoną figurką (glify szachowe w większości fontów są drobne). */
export function Fig({ san }: { san: string }) {
  const g = FIGURINE[san[0]];
  if (!g) return <>{san}</>;
  return (
    <>
      <span className="mr-px inline-block align-[-0.08em] text-[1.3em] leading-none">{g}</span>
      {san.slice(1)}
    </>
  );
}

export function MoveChip({ san }: { san: string }) {
  return (
    <span className="mx-0.5 inline-flex items-center rounded bg-panel2 px-1.5 py-px font-mono text-[0.92em] text-fg ring-1 ring-border">
      <Fig san={san} />
    </span>
  );
}

/** Tekst trenera: ruchy w znacznikach [[SAN]] renderowane jako wyróżnione „chipy”. */
export function CoachText({ text, className }: { text: string; className?: string }) {
  const parts = text.split(/(\[\[[^\[\]]{1,12}\]\])/g);
  return (
    <span className={className}>
      {parts.map((p, i) => {
        const m = p.match(/^\[\[(.+)\]\]$/);
        return m ? <MoveChip key={i} san={m[1]} /> : <Fragment key={i}>{p}</Fragment>;
      })}
    </span>
  );
}

export function SanLine({ sans, startFen }: { sans: string[]; startFen: string }) {
  const parts = startFen.split(" ");
  let moveNo = Number(parts[5] ?? 1);
  let white = parts[1] === "w";
  return (
    <span className="font-mono">
      {sans.map((san, i) => {
        const label = white ? `${moveNo}.` : i === 0 ? `${moveNo}…` : "";
        if (!white) moveNo += 1;
        white = !white;
        return (
          <span key={i} className="mr-1.5 whitespace-nowrap">
            {label && <span className="text-muted">{label} </span>}
            <Fig san={san} />
          </span>
        );
      })}
    </span>
  );
}
