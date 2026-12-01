export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(path, { ...init, headers, credentials: "same-origin", cache: "no-store" });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : Array.isArray(data?.detail) ? data.detail[0]?.msg : null;
    throw new ApiError(detail || `Błąd ${res.status}`, res.status);
  }
  return data as T;
}

export type User = { id: string; email: string; display_name: string | null; target_rating: number };

export type SyncRun = {
  id: string;
  trigger: string;
  status: "running" | "ok" | "error";
  started_at: string;
  finished_at: string | null;
  fetched: number;
  inserted: number;
  duplicates: number;
  skipped: number;
  http_status: number | null;
  error: string | null;
};

export type Account = {
  id: string;
  platform: "chesscom" | "lichess";
  username: string;
  auto_sync: boolean;
  last_synced_at: string | null;
  sync_pending: boolean;
  game_count: number;
  last_run: SyncRun | null;
  ratings: Record<string, number>;
};

export type GameListItem = {
  id: string;
  source: "chesscom" | "lichess" | "pgn_import";
  played_at: string | null;
  time_class: string | null;
  time_control: string | null;
  rated: boolean | null;
  user_color: "white" | "black" | null;
  opponent_name: string | null;
  opponent_rating: number | null;
  user_rating: number | null;
  result: string;
  user_result: "win" | "draw" | "loss" | null;
  opening_name: string | null;
  eco: string | null;
  ply_count: number;
  accuracy: number | null;
  blunders: number | null;
  mistakes: number | null;
  analysis_status: string | null;
};

export type GamePage = { items: GameListItem[]; total: number; page: number; page_size: number };

export type MoveEval = {
  ply: number;
  color: "white" | "black";
  cp_before: number | null;
  mate_before: number | null;
  cp_after: number | null;
  mate_after: number | null;
  best_uci: string | null;
  best_san: string | null;
  best_pv: string[] | null;
  played_pv: string[] | null;
  alt_lines: { cp: number | null; mate: number | null; pv: string[] }[] | null;
  win_before: number;
  win_after: number;
  win_loss: number;
  classification: Classification;
  phase: "opening" | "middlegame" | "endgame";
  tags: string[];
};

export type Classification = "best" | "excellent" | "good" | "inaccuracy" | "mistake" | "blunder";

export type KeyMoment = {
  ply: number;
  move_number: number;
  color: "white" | "black";
  fen: string;
  played: string;
  best: string | null;
  best_line: string[];
  refutation: string[];
  classification: Classification;
  tags: string[];
  phase: string;
  win_before: number;
  win_after: number;
};

export type PhaseStats = {
  moves: number;
  accuracy: number;
  avg_win_loss: number;
  inaccuracies: number;
  mistakes: number;
  blunders: number;
};

export type GameDetail = {
  id: string;
  source: string;
  url: string | null;
  played_at: string | null;
  time_class: string | null;
  time_control: string | null;
  rated: boolean | null;
  user_color: "white" | "black" | null;
  white: { name: string | null; rating: number | null };
  black: { name: string | null; rating: number | null };
  result: string;
  user_result: string | null;
  termination: string | null;
  eco: string | null;
  opening_name: string | null;
  initial_fen: string | null;
  pgn: string;
  platform_accuracy: Record<string, number> | null;
  moves: { ply: number; san: string; uci: string; fen_before: string; clock_ms: number | null; time_spent_ms: number | null }[];
  analysis_status: string | null;
  evals: MoveEval[];
  report: null | {
    engine_version: string;
    accuracy: { white: number | null; black: number | null };
    acpl: { white: number | null; black: number | null };
    counts: Record<string, Record<string, Record<string, number>>>;
    key_moments: KeyMoment[];
    phase_summary: Record<string, Record<string, PhaseStats>>;
  };
};

export type ResultSummary = { games: number; wins: number; draws: number; losses: number; score_pct: number | null };

export type Dashboard = {
  target_rating: number;
  accounts: { platform: string; username: string; last_synced_at: string | null }[];
  current_ratings: { platform: string; time_class: string; rating: number; games: number; peak: number }[];
  rating_history: Record<string, { date: string; rating: number }[]>;
  total_games: number;
  results: {
    all: ResultSummary;
    white: ResultSummary;
    black: ResultSummary;
    by_time_class: Record<string, ResultSummary>;
    by_source: Record<string, ResultSummary>;
  };
  quality: {
    analysed_games: number;
    avg_accuracy: number | null;
    recent_accuracy: number | null;
    accuracy_trend: { date: string | null; accuracy: number }[];
    errors_by_phase: { phase: string; moves: number; inaccuracy: number; mistake: number; blunder: number; per_100_moves: number | null }[];
    top_tags: { tag: string; count: number }[];
  };
  analysis_queue: Record<string, number>;
};

// ---------------------------------------------------------------- Etap 2: trener

export type CoachStatus = { configured: boolean; model: string };

export type Explanation = {
  game_id: string;
  ply: number;
  model: string;
  created_at: string;
  error_type: "tactical" | "strategic" | "mixed";
  headline: string;
  why_wrong: string;
  what_was_missed: string;
  thinking_steps: { step: number; comment: string }[];
  lesson: string;
};

export type TrainingPosition = {
  id: string;
  fen: string;
  color: "white" | "black";
  phase: string;
  move_label: string;
  difficulty: number;
  attempts: number;
  game: {
    id: string;
    played_at: string | null;
    opponent: string | null;
    opponent_rating: number | null;
    time_class: string | null;
    opening: string | null;
    source: string;
  } | null;
};

export type TrainingNext = {
  position: TrainingPosition | null;
  queue: { due: number; new: number; level: number; kind?: "review" | "new" };
};

export type MoveCheck = { san: string; correct: boolean; loss: number; win: number; reply: string[] | null };

export type EvaluatedMove = MoveCheck & { uci: string; hangs_piece?: boolean };

export type Solution = {
  solutions: { uci: string; san: string; win: number; line: string[] }[];
  themes: string[];
  played_san: string;
  played_uci: string;
  played_win: number;
  best_win: number;
  refutation: string[];
  classification: string;
  ply: number;
  facts: {
    inventory: { in_check: boolean; checks: string[]; captures: string[]; my_hanging: string[]; their_hanging: string[] };
    threat: { line: string[]; win_if_ignored: number; serious: boolean } | null;
  } | null;
};

export type CompleteResult = {
  attempt_id: string;
  solved: boolean;
  quality: number;
  error_type: string | null;
  candidates: EvaluatedMove[];
  chosen: EvaluatedMove | null;
  next_review: string | null;
  solution: Solution;
};

export type Feedback = {
  verdict: string;
  threats: string;
  candidates: string;
  calculation: string;
  plan: string;
  main_error: string;
  next_time: string[];
  model: string;
};

export type TrainingStats = {
  positions: number;
  due: number;
  new: number;
  attempts: number;
  solved: number;
  level: number;
  themes: Record<string, { attempts: number; success_pct: number | null; avg_time_s: number | null }>;
  available_themes: Record<string, number>;
  error_types: Record<string, number>;
};

export type Diagnosis = {
  id: string;
  model: string;
  created_at: string;
  content: {
    summary: string;
    top_errors: { title: string; evidence: string; game_ref: string }[];
    patterns: string[];
    biggest_weakness: { area: string; evidence: string };
    self_assessment: { claim: string; verdict: string; evidence: string }[];
    next_focus: { area: string; why: string; exercise: string; share_pct: number }[];
  };
};

// ---------------------------------------------------------------- Etap 3: system edukacyjny

export type RepertoireLine = {
  id: string;
  opening_key: string;
  line_key: string;
  color: "white" | "black";
  name: string;
  kind: "main" | "sideline" | "trap";
  moves_san: string[];
  moves_uci: string[];
  comment: string | null;
  enabled: boolean;
  attempts: number;
  successes: number;
  due_at: string | null;
  due: boolean;
  is_new: boolean;
  priority_reason: string | null;
};

export type Opening = {
  key: string;
  color: "white" | "black";
  name: string;
  eco: string;
  summary: string;
  ideas: string[];
  plans: string[];
  structures: string[];
  typical_mistakes: string[];
  middlegame: string;
  lines: RepertoireLine[];
};

export type RepertoireReport = {
  games_checked: number;
  outside_repertoire: number;
  openings: { key: string; name: string; color: string; games: number; score_pct: number | null; avg_book_moves: number }[];
  deviations: {
    game_id: string;
    played_at: string | null;
    opponent: string | null;
    result: string | null;
    color: string;
    ply: number;
    move: string;
    expected: string[];
    lines: string[];
  }[];
  opponent_novelties: { opening: string; move: string; fen: string; known: string[]; game_id: string; count: number }[];
};

export type EndgameExercise = {
  key: string;
  title: string;
  fen: string;
  goal: "mate" | "promote" | "draw";
  max_moves: number;
  color: "white" | "black";
  attempts: number;
  successes: number;
  best_moves: number | null;
  due: boolean;
};

export type EndgameCourse = {
  levels: { level: number; title: string; focus: string; exercises: EndgameExercise[]; done: number; total: number }[];
};

export type EndgameMove = {
  user_san: string;
  moves_made: number;
  reply: { uci: string; san: string } | null;
  fen: string;
  status: "continue" | "success" | "fail";
  message: string;
  win?: number;
  best_was?: string | null;
  lesson?: string;
};

export type ReviewToday = { training: number; openings: number; openings_from_games: number; endgames: number; total: number };

export type ProgressWeek = {
  week: string;
  games: number;
  score_pct: number | null;
  accuracy: number | null;
  errors_per_100: number | null;
  blunders_per_100: number | null;
  study_minutes: number;
  minutes_by_area: Record<string, number>;
  training_success_pct: number | null;
};
export type Adaptive = { tactics_level: number; endgame_level: number; new_lines_per_day: number };
export type ProgressHistory = { weeks: ProgressWeek[]; adaptive: Adaptive };

type Trend = "better" | "worse" | "same" | "no_data";
export type Recurring = {
  window_days: number;
  moves_recent: number;
  moves_before: number;
  areas: { key: string; label: string; recent: number | null; before: number | null; count: number; trend: Trend }[];
  tags: { key: string; recent: number | null; before: number | null; count: number; trend: Trend }[];
  thinking: { key: string; recent_pct: number | null; before_pct: number | null; count: number; trend: Trend }[];
  attempts_recent: number;
  enough_data: boolean;
  min_moves: number;
};

export type PlanArea = {
  area: string;
  label: string;
  minutes: number;
  weakness: number | null;
  reason: string;
  tasks: string[];
};
export type WeekPlan = {
  id: string;
  week_start: string;
  weekly_minutes: number;
  weekly_hours: number;
  areas: PlanArea[];
  inputs: { adaptive: Adaptive; main_rating: { platform: string; time_class: string; rating: number } | null };
  progress: { minutes: Record<string, number>; items: Record<string, number>; games: number; total_minutes: number };
};

export type Roadmap = {
  started: string | null;
  elapsed_days?: number;
  horizon_days?: number;
  target_rating?: number;
  checkpoint?: {
    date: string;
    criteria: { label: string; start: number | null; target: number | null; now: number | null; met: boolean }[];
  };
  quarters?: { quarter: number; until: string; focus: string; rating: number | null }[];
};

export type WeeklyReport = {
  id: string;
  week_start: string;
  facts: {
    results: { games: number; wins: number; draws: number; losses: number; score_pct: number | null };
    accuracy: number | null;
    accuracy_prev: number | null;
    errors: { blunders_per_100: number | null; errors_per_100: number | null };
    done_total: number;
    planned_total: number | null;
  };
  content: { highlights: string[]; coach?: { summary: string; problems: string[]; focus: string[] } };
  created_at: string;
};
