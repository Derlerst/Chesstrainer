export const PLATFORM: Record<string, string> = { chesscom: "Chess.com", lichess: "Lichess", pgn_import: "Import PGN" };
export const TIME_CLASS: Record<string, string> = {
  ultrabullet: "UltraBullet",
  bullet: "Bullet",
  blitz: "Blitz",
  rapid: "Rapid",
  classical: "Klasyczne",
  daily: "Daily",
};
export const PHASE: Record<string, string> = { opening: "Debiut", middlegame: "Gra środkowa", endgame: "Końcówka" };
export const CLASS_LABEL: Record<string, string> = {
  best: "Najlepszy",
  excellent: "Świetny",
  good: "Dobry",
  inaccuracy: "Niedokładność",
  mistake: "Błąd",
  blunder: "Poważny błąd",
};
export const CLASS_SYMBOL: Record<string, string> = {
  best: "★",
  excellent: "",
  good: "",
  inaccuracy: "?!",
  mistake: "?",
  blunder: "??",
};
export const TAG_LABEL: Record<string, string> = {
  hanging_piece: "Pozostawiona figura",
  missed_mate: "Przegapiony mat",
  allowed_mate: "Dopuszczony mat",
  missed_win: "Przegapiona wygrana",
  hard_to_find: "Trudny do znalezienia",
  time_trouble: "Niedoczas",
};
export const RESULT_LABEL: Record<string, string> = { win: "Wygrana", draw: "Remis", loss: "Przegrana" };

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("pl-PL", { day: "2-digit", month: "short", year: "numeric" });
}

export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("pl-PL", { dateStyle: "medium", timeStyle: "short" });
}

export function winWhite(cp: number | null, mate: number | null): number {
  if (mate !== null && mate !== undefined) return mate > 0 ? 100 : 0;
  if (cp === null || cp === undefined) return 50;
  const c = Math.max(-1000, Math.min(1000, cp));
  return 50 + 50 * (2 / (1 + Math.exp(-0.00368208 * c)) - 1);
}

export function fmtEval(cp: number | null, mate: number | null): string {
  if (mate !== null && mate !== undefined) return mate > 0 ? `M${mate}` : `-M${Math.abs(mate)}`;
  if (cp === null || cp === undefined) return "0.0";
  const v = cp / 100;
  return (v > 0 ? "+" : "") + v.toFixed(1);
}

export const THEME_LABEL: Record<string, string> = {
  mate: "Mat",
  fork: "Widełki",
  pin: "Związanie",
  discovered_attack: "Atak z odsłony",
  double_attack: "Podwójny atak",
  sacrifice: "Ofiara",
  hanging_piece: "Wisząca figura",
  defense: "Obrona",
  endgame: "Końcówka",
  positional: "Decyzja pozycyjna",
};

export const ERROR_TYPE_LABEL: Record<string, string> = {
  skipped_threat_check: "Pominięta groźba przeciwnika",
  too_few_candidates: "Za mało kandydatów",
  left_piece_hanging: "Zostawiona figura",
  missed_mate: "Przegapiony mat",
  ignored_threat: "Zignorowana groźba",
  wrong_plan: "Zły plan",
  calculation: "Błąd w liczeniu",
};

export const VERDICT_LABEL: Record<string, string> = {
  confirmed: "Potwierdzone",
  partly: "Częściowo",
  not_confirmed: "Niepotwierdzone",
  insufficient_data: "Za mało danych",
};
