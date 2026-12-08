// Types mirroring the backend's response models (backend/app/schemas/*).

export type UUID = string;
export type Difficulty = "easy" | "normal" | "hard";
export type AnswerValue = "yes" | "no" | "unknown";

export interface ApiErrorBody {
  error: { code: string; message: string; request_id?: string; details?: unknown };
}

// ---------------------------------------------------------------- users
export interface Profile {
  display_name: string | null;
  bio: string | null;
  country_code: string | null;
  favorite_club: string | null;
  avatar_preset: string;
  avatar_color: string;
}

export interface Me {
  id: UUID;
  /** `null` for guests. */
  email: string | null;
  username: string;
  role: string;
  email_verified: boolean;
  /** Guests play without signing up; streaks and leaderboard places need an account. */
  is_guest: boolean;
  /** `false` for guests and Google-only accounts. */
  has_password: boolean;
  /** Linked sign-in providers, e.g. `["google"]`. */
  providers: string[];
  created_at: string;
  profile: Profile;
}

export interface AuthProviders {
  password: boolean;
  google: boolean;
}

export interface PublicUser {
  id: UUID;
  username: string;
  display_name: string | null;
  avatar_preset: string;
  avatar_color: string;
}

export interface Statistics {
  daily_played: number;
  daily_won: number;
  daily_lost: number;
  daily_completion_rate: number;
  daily_average_guesses: number | null;
  daily_current_streak: number;
  daily_best_streak: number;
  daily_total_score: number;
  mp_played: number;
  mp_won: number;
  mp_win_rate: number;
  mp_correct_guesses: number;
  mp_questions_asked: number;
  mp_total_score: number;
  games_played: number;
  games_won: number;
  games_lost: number;
}

export interface Achievement {
  code: string;
  name: string;
  description: string;
  icon: string;
  unlocked_at: string | null;
}

export interface PublicProfile {
  user: PublicUser;
  bio: string | null;
  country_code: string | null;
  favorite_club: string | null;
  member_since: string;
  statistics: Statistics;
  achievements: Achievement[];
}

export type Board = "daily_score" | "daily_wins" | "daily_streak" | "multiplayer_wins" | "multiplayer_score";
export type Period = "all_time" | "weekly";

export interface LeaderboardEntry {
  rank: number;
  score: number;
  user: PublicUser;
}

export interface Leaderboard {
  board: Board;
  period: Period;
  entries: LeaderboardEntry[];
  me: LeaderboardEntry | null;
}

// ---------------------------------------------------------------- daily
export type DailyStatus = "not_started" | "in_progress" | "won" | "lost" | "gave_up";
export type AttributeStatus = "match" | "close" | "miss" | "unknown";

export interface PlayerSuggestion {
  id: UUID;
  name: string;
  birth_year: number | null;
  nationality: string | null;
  position: string | null;
  matched_alias?: string | null;
}

export interface AttributeFeedback {
  key: string;
  label: string;
  status: AttributeStatus;
  hint: string | null;
  direction?: "same" | "earlier" | "later" | null;
}

export interface DailyGuess {
  guess_number: number;
  player_id: UUID;
  name: string;
  similarity: number;
  rank: number | null;
  temperature: string;
  attributes: AttributeFeedback[];
  is_correct: boolean;
  created_at: string;
}

export interface DailyAnswer {
  id: UUID;
  name: string;
  description: string | null;
  born: string | null;
  nationalities: string[];
  positions: string[];
  clubs: string[];
  national_teams: string[];
  awards: string[];
}

export interface DailyState {
  date: string;
  difficulty: Difficulty;
  status: DailyStatus;
  playable: boolean;
  max_attempts: number;
  guess_count: number;
  guesses_left: number;
  pool_size: number;
  best_rank: number | null;
  score: number;
  hint_detail: "full" | "partial" | "minimal";
  guesses: DailyGuess[];
  answer: DailyAnswer | null;
  next_reset_at: string;
}

export interface DailySummary {
  difficulty: Difficulty;
  status: DailyStatus;
  max_attempts: number;
  guess_count: number;
  best_rank: number | null;
  score: number;
}

export interface DailyOverview {
  date: string;
  next_reset_at: string;
  current_streak: number;
  difficulties: DailySummary[];
}

export interface GuessResult {
  guess: DailyGuess;
  state: DailyState;
  unlocked_achievements: string[];
}

export interface DailyHistoryItem {
  date: string;
  difficulty: Difficulty;
  status: DailyStatus;
  guess_count: number;
  best_rank: number | null;
  score: number;
  answer_name: string | null;
}

// ---------------------------------------------------------------- rooms & matchmaking
export interface RoomMember {
  user: PublicUser;
  seat: number;
  is_ready: boolean;
  is_owner: boolean;
  online: boolean;
}

export interface Room {
  id: UUID;
  code: string;
  invite_token: string;
  kind: "private" | "matchmade";
  status: "open" | "in_game" | "closed" | "expired";
  max_players: number;
  owner_id: UUID;
  members: RoomMember[];
  active_session_id: UUID | null;
  last_session_id: UUID | null;
  can_start: boolean;
  expires_at: string;
}

export interface MatchmakingStatus {
  status: "idle" | "waiting" | "matched";
  waiting_since: string | null;
  players_waiting: number;
  room_id: UUID | null;
  session_id: UUID | null;
}

// ---------------------------------------------------------------- games
export interface FactSheet {
  id: UUID;
  name: string;
  full_name?: string | null;
  description?: string | null;
  biography?: string | null;
  born?: string | null;
  birth_place?: string | null;
  deceased?: boolean | null;
  playing_status?: string | null;
  height_cm?: number | null;
  preferred_foot?: string | null;
  nationalities: string[];
  positions: string[];
  clubs: { club: string; years: string; loan: boolean; youth: boolean; leagues: string[] }[];
  national_teams: { team: string; caps: number | null; goals: number | null; years: string }[];
  awards: string[];
  source_note?: string | null;
}

export type ParticipantStatus = "playing" | "solved" | "failed" | "forfeited" | "left";

export interface Participant {
  user: PublicUser;
  seat: number;
  status: ParticipantStatus;
  questions_asked: number;
  wrong_guesses: number;
  solved_order: number | null;
  score: number;
  online: boolean;
  has_selected: boolean;
  is_turn: boolean;
}

export interface LogEntry {
  id: UUID;
  kind: "question" | "guess";
  user_id: UUID;
  answerer_id: UUID | null;
  turn_number: number;
  created_at: string;
  question_kind?: "structured" | "free_text" | null;
  text?: string | null;
  status?: "pending" | "answered" | null;
  answer?: AnswerValue | null;
  answer_source?: string | null;
  evidence?: Record<string, unknown> | null;
  guessed_name?: string | null;
  is_correct?: boolean | null;
}

export interface KnownFootballer {
  target_user_id: UUID;
  player_id: UUID;
  name: string;
}

export interface GameResult {
  user: PublicUser;
  rank: number;
  score: number;
  solved: boolean;
  is_winner: boolean;
  questions_asked: number;
  wrong_guesses: number;
  footballer: KnownFootballer | null;
  selected_by: PublicUser | null;
}

export interface GameState {
  id: UUID;
  room_id: UUID;
  status: "selecting" | "playing" | "completed" | "abandoned";
  phase: "selecting" | "asking" | "awaiting_answer" | "completed" | "abandoned";
  version: number;
  phase_deadline: string | null;
  turn_number: number;
  round_number: number;
  current_turn_user_id: UUID | null;
  limits: {
    max_questions: number;
    max_final_guesses: number;
    selection_timeout_seconds: number;
    turn_timeout_seconds: number;
    answer_timeout_seconds: number;
  };
  me: {
    user_id: UUID;
    status: string;
    is_my_turn: boolean;
    questions_left: number;
    guesses_left: number;
    can_ask_free_text: boolean;
  };
  participants: Participant[];
  selection_task: { target: PublicUser; selected: boolean; is_auto: boolean; footballer: FactSheet | null } | null;
  assignment: { selector: PublicUser; ready: boolean } | null;
  known_footballers: KnownFootballer[];
  pending_answer: { id: UUID; asker: PublicUser; text: string; deadline: string | null } | null;
  log: LogEntry[];
  results: GameResult[] | null;
}

export interface QuestionTemplate {
  code: string;
  group: string;
  label: string;
  text: string;
  param: string | null;
}

export interface Option {
  value: string;
  label: string;
  detail?: string | null;
}

export interface TemplateCatalogue {
  templates: QuestionTemplate[];
  options: Record<string, Option[]>;
}

export interface ActionResult {
  ok: boolean;
  version: number;
  question_id?: UUID | null;
  answer?: AnswerValue | null;
  correct?: boolean | null;
}
