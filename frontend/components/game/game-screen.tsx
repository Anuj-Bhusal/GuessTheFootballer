"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleHelp, Eye, Flag, Hourglass, LogOut, MessageCircleQuestion, PartyPopper, Swords, Target, UserRound } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";
import { useSignedInUser } from "@/components/app/auth-gate";
import { ErrorState, NotFoundState, PageSkeleton } from "@/components/app/states";
import { Avatar } from "@/components/avatar";
import { FactSheetCard } from "@/components/game/fact-sheet";
import { GameLog } from "@/components/game/game-log";
import { PhaseTimer } from "@/components/game/phase-timer";
import { PlayerSearch } from "@/components/game/player-search";
import { PlayersPanel } from "@/components/game/players-panel";
import { FreeTextQuestion, StructuredQuestion } from "@/components/game/question-composer";
import { ResultsTable } from "@/components/game/results";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { LiveRegion } from "@/components/ui/live-region";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { errorMessage, newActionId, post } from "@/lib/api";
import { keys, useCurrentRoom, useGame, useTemplates } from "@/lib/queries";
import type { ActionResult, AnswerValue, GameState, PlayerSuggestion, PublicUser } from "@/lib/types";
import { cn, displayName } from "@/lib/utils";

const PHASE_LABEL: Record<GameState["phase"], string> = {
  selecting: "Picking footballers",
  asking: "Asking",
  awaiting_answer: "Waiting for an answer",
  completed: "Full time",
  abandoned: "Abandoned",
};

function useGameActions(sessionId: string) {
  const queryClient = useQueryClient();
  const refresh = () => void queryClient.invalidateQueries({ queryKey: keys.game(sessionId) });
  const onError = (err: unknown) => {
    toast.error(errorMessage(err));
    refresh();
  };

  const select = useMutation({
    mutationFn: (player: PlayerSuggestion) => post<ActionResult>(`/games/${sessionId}/selection`, { player_id: player.id }),
    onSuccess: refresh,
    onError,
  });
  const ask = useMutation({
    mutationFn: (body: { template_code?: string; param?: string | number | null; text?: string }) =>
      post<ActionResult>(`/games/${sessionId}/questions`, { client_action_id: newActionId(), ...body }),
    onSuccess: (result) => {
      if (result.answer) {
        const label = { yes: "Yes", no: "No", unknown: "Unknown" }[result.answer];
        toast(`Answer: ${label}`, {
          description: result.answer === "unknown" ? "The data doesn't cover this, so it isn't counted as a No." : undefined,
        });
      }
      refresh();
    },
    onError,
  });
  const answer = useMutation({
    mutationFn: ({ questionId, value }: { questionId: string; value: AnswerValue }) =>
      post<ActionResult>(`/games/${sessionId}/questions/${questionId}/answer`, { value }),
    onSuccess: refresh,
    onError,
  });
  const guess = useMutation({
    mutationFn: (player: PlayerSuggestion) =>
      post<ActionResult>(`/games/${sessionId}/guess`, { client_action_id: newActionId(), player_id: player.id }),
    onSuccess: (result) => {
      if (result.correct) toast.success("Correct! You unmasked your footballer.");
      else toast.error("Not quite. That's not your footballer.");
      refresh();
    },
    onError,
  });
  const leave = useMutation({
    mutationFn: () => post(`/games/${sessionId}/leave`),
    onSuccess: refresh,
    onError,
  });
  return { select, ask, answer, guess, leave };
}

export function GameScreen() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const me = useSignedInUser();
  const router = useRouter();
  const { data: game, isPending, isError, error, refetch } = useGame(sessionId);
  const { data: room } = useCurrentRoom();
  const actions = useGameActions(sessionId);

  const users = React.useMemo(() => {
    const map = new Map<string, PublicUser>();
    for (const p of game?.participants ?? []) map.set(p.user.id, p.user);
    return map;
  }, [game?.participants]);

  const announcement = useGameAnnouncement(game ?? null, users);

  if (isPending) return <PageSkeleton />;
  if (isError) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!game) return <NotFoundState title="Game not found" body="This game doesn't exist or you weren't part of it." href="/play" cta="Back to multiplayer" />;

  const finished = game.status === "completed" || game.status === "abandoned";
  const currentPlayer = game.current_turn_user_id ? users.get(game.current_turn_user_id) : undefined;
  const newGameId = room?.id === game.room_id && room.active_session_id && room.active_session_id !== game.id ? room.active_session_id : null;

  return (
    <div className="space-y-6">
      <LiveRegion message={announcement} />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="font-display text-3xl font-extrabold uppercase">{PHASE_LABEL[game.phase]}</h1>
          {game.status === "playing" && <Badge>Round {game.round_number}</Badge>}
          {!finished && <PhaseTimer deadline={game.phase_deadline} />}
        </div>
        {!finished && game.me.status === "playing" && <LeaveButton onLeave={() => actions.leave.mutate()} pending={actions.leave.isPending} />}
      </div>

      {newGameId && (
        <div className="flex items-center justify-between rounded-2xl border border-pitch/40 bg-pitch/8 p-4">
          <span className="font-semibold">A new game has started in your room.</span>
          <Button onClick={() => router.push(`/game/${newGameId}`)}>Join it</Button>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="min-w-0 space-y-6">
          {game.pending_answer && game.selection_task?.footballer && (
            <AnswerPrompt game={game} onAnswer={(value) => actions.answer.mutate({ questionId: game.pending_answer!.id, value })} pending={actions.answer.isPending} />
          )}

          {finished ? (
            <Finished game={game} meId={me.id} inRoom={room?.id === game.room_id} />
          ) : game.phase === "selecting" ? (
            <SelectionPanel game={game} onSelect={(p) => actions.select.mutateAsync(p).then(() => undefined, () => undefined)} pending={actions.select.isPending} />
          ) : (
            <PlayPanel game={game} currentPlayer={currentPlayer} actions={actions} />
          )}

          {game.status !== "selecting" && (
            <section className="rounded-2xl border border-line bg-surface p-5">
              <GameLog entries={game.log} users={users} meId={me.id} />
            </section>
          )}
        </div>

        <aside className="space-y-4 lg:sticky lg:top-24 lg:self-start">
          <section className="rounded-2xl border border-line bg-surface p-3">
            <h2 className="px-2 pt-1 pb-2 text-xs font-semibold tracking-widest text-faint uppercase">Players</h2>
            <PlayersPanel game={game} meId={me.id} />
          </section>
          {game.selection_task && <YourPick game={game} />}
          {game.known_footballers.length > 0 && !finished && (
            <section className="rounded-2xl border border-line bg-surface p-4">
              <h2 className="mb-2 flex items-center gap-2 text-xs font-semibold tracking-widest text-faint uppercase">
                <Eye className="size-3.5" /> Footballers you know
              </h2>
              <ul className="space-y-1.5 text-sm">
                {game.known_footballers.map((k) => (
                  <li key={k.target_user_id} className="flex justify-between gap-3">
                    <span className="truncate text-muted">{users.get(k.target_user_id) ? displayName(users.get(k.target_user_id)!) : "Player"}</span>
                    <span className="truncate font-semibold">{k.name}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-faint">Don&apos;t spoil it for them!</p>
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}

/** Short spoken updates for screen-reader users: turns, questions to answer, full time. */
function useGameAnnouncement(game: GameState | null, users: Map<string, PublicUser>): string | null {
  const turnKey = game ? `${game.phase}:${game.current_turn_user_id}:${game.turn_number}` : "";
  const pendingId = game?.pending_answer?.id;
  const status = game?.status;
  // "Storing information from previous renders": compare with the last snapshot during render.
  const [seen, setSeen] = React.useState({ turnKey, pendingId, status, message: null as string | null });

  if (game && (seen.turnKey !== turnKey || seen.pendingId !== pendingId || seen.status !== status)) {
    let message: string | null = null;
    if (status !== seen.status && (status === "completed" || status === "abandoned")) {
      message = "Full time. The results are in.";
    } else if (pendingId && pendingId !== seen.pendingId && game.pending_answer) {
      message = `${displayName(game.pending_answer.asker)} asks: ${game.pending_answer.text}. Answer yes, no or unknown.`;
    } else if (turnKey !== seen.turnKey && game.phase === "asking") {
      const player = game.current_turn_user_id ? users.get(game.current_turn_user_id) : undefined;
      message = game.me.is_my_turn ? "It's your turn." : player ? `${displayName(player)}'s turn.` : null;
    }
    setSeen({ turnKey, pendingId, status, message: message ?? seen.message });
  }
  return seen.message;
}

function LeaveButton({ onLeave, pending }: { onLeave: () => void; pending: boolean }) {
  const [open, setOpen] = React.useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="ghost" size="sm">
          <LogOut /> Leave game
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogTitle>Leave this game?</DialogTitle>
        <DialogDescription>
          You&apos;ll forfeit this game and the others carry on without you. Leaving can&apos;t be undone.
        </DialogDescription>
        <div className="mt-6 flex justify-end gap-2">
          <DialogClose asChild>
            <Button variant="ghost">Stay</Button>
          </DialogClose>
          <Button
            variant="danger"
            loading={pending}
            onClick={() => {
              onLeave();
              setOpen(false);
            }}
          >
            Leave game
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function SelectionPanel({ game, onSelect, pending }: { game: GameState; onSelect: (p: PlayerSuggestion) => Promise<void>; pending: boolean }) {
  const task = game.selection_task;
  if (!task) return null;
  if (task.selected && task.footballer) {
    const waiting = game.participants.filter((p) => !p.has_selected).length;
    return (
      <section className="rounded-2xl border border-pitch/40 bg-surface p-6">
        <div className="flex items-center gap-2 text-sm text-pitch">
          <Hourglass className="size-4" /> {waiting > 0 ? `Waiting for ${waiting} more ${waiting === 1 ? "pick" : "picks"}…` : "Starting…"}
        </div>
        <h2 className="mt-2 font-display text-2xl font-bold uppercase">
          You picked for {displayName(task.target)}
          {task.is_auto && <span className="ml-2 text-sm font-normal text-muted normal-case">(picked automatically)</span>}
        </h2>
        <div className="mt-4 rounded-xl border border-line bg-surface-2 p-4">
          <FactSheetCard sheet={task.footballer} compact />
        </div>
      </section>
    );
  }
  return (
    <section className="rounded-2xl border border-line bg-surface p-6">
      <div className="flex items-center gap-3">
        <Avatar preset={task.target.avatar_preset} color={task.target.avatar_color} size="lg" />
        <div>
          <div className="text-xs font-semibold tracking-widest text-gold uppercase">Your secret mission</div>
          <h2 className="font-display text-3xl font-extrabold uppercase">Pick a footballer for {displayName(task.target)}</h2>
        </div>
      </div>
      <p className="mt-3 text-sm text-muted">
        They&apos;ll try to work out who it is. You&apos;ll see the fact sheet so you can answer their questions. If the
        timer runs out, a footballer is picked for you.
      </p>
      <div className="mt-5">
        <PlayerSearch
          endpoint={`/games/${game.id}/search`}
          onPick={onSelect}
          pending={pending}
          actionLabel="Pick"
          placeholder="Search any footballer…"
          autoFocus
        />
      </div>
    </section>
  );
}

function AnswerPrompt({ game, onAnswer, pending }: { game: GameState; onAnswer: (value: AnswerValue) => void; pending: boolean }) {
  const question = game.pending_answer!;
  const sheet = game.selection_task!.footballer!;
  return (
    <section className="animate-rise rounded-2xl border-2 border-gold/60 bg-gold/5 p-5 shadow-[0_0_40px_-12px_rgb(246_195_68/0.5)]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-semibold tracking-widest text-gold uppercase">
          <MessageCircleQuestion className="size-4" /> {displayName(question.asker)} asks about {sheet.name}
        </div>
        <PhaseTimer deadline={question.deadline} />
      </div>
      <p className="mt-3 font-display text-2xl font-bold">&ldquo;{question.text}&rdquo;</p>
      <div className="mt-4 grid grid-cols-3 gap-2">
        <Button className="h-12" onClick={() => onAnswer("yes")} disabled={pending}>
          Yes
        </Button>
        <Button className="h-12" variant="danger" onClick={() => onAnswer("no")} disabled={pending}>
          No
        </Button>
        <Button className="h-12" variant="secondary" onClick={() => onAnswer("unknown")} disabled={pending}>
          <CircleHelp /> Unknown
        </Button>
      </div>
      <p className="mt-3 text-xs text-muted">Answer honestly. If you&apos;re not sure, Unknown is the fair answer.</p>
      <details className="mt-3 rounded-xl border border-line bg-surface p-3">
        <summary className="cursor-pointer text-sm font-semibold">Fact sheet</summary>
        <div className="mt-3">
          <FactSheetCard sheet={sheet} compact />
        </div>
      </details>
    </section>
  );
}

function PlayPanel({
  game,
  currentPlayer,
  actions,
}: {
  game: GameState;
  currentPlayer?: PublicUser;
  actions: ReturnType<typeof useGameActions>;
}) {
  const { data: catalogue } = useTemplates();
  const meStatus = game.me.status;
  const selector = game.assignment?.selector;

  if (meStatus !== "playing") {
    const copy: Record<string, [string, string]> = {
      solved: ["You solved it!", "Sit back while the others finish. Results appear at full time."],
      failed: ["Out of guesses", "You're out of the running for this game, but you can still answer questions about your pick."],
      forfeited: ["Forfeited", "You missed too many turns in a row. The others are still playing."],
      left: ["You left this game", "The others are still playing."],
    };
    const [title, body] = copy[meStatus] ?? ["Spectating", ""];
    return (
      <section className={cn("rounded-2xl border p-6", meStatus === "solved" ? "border-pitch/50 bg-pitch/8" : "border-line bg-surface")}>
        <div className="flex items-center gap-3">
          {meStatus === "solved" ? <PartyPopper className="size-6 text-pitch" /> : <Flag className="size-6 text-muted" />}
          <h2 className="font-display text-2xl font-bold uppercase">{title}</h2>
        </div>
        <p className="mt-2 text-sm text-muted">{body}</p>
      </section>
    );
  }

  const myTurn = game.me.is_my_turn;
  return (
    <section className="rounded-2xl border border-line bg-surface">
      <div className="flex flex-wrap items-center gap-4 border-b border-line p-5">
        <span className="flex size-14 items-center justify-center rounded-2xl bg-surface-3 text-faint ring-1 ring-line-strong">
          <UserRound className="size-8" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="text-xs font-semibold tracking-widest text-faint uppercase">Your mystery footballer</div>
          <div className="font-display text-2xl font-bold uppercase">
            {selector ? `Picked by ${displayName(selector)}` : "Hidden"}
          </div>
        </div>
        <div className="flex gap-4 text-center">
          <Counter label="Questions left" value={game.me.questions_left} />
          <Counter label="Guesses left" value={game.me.guesses_left} danger={game.me.guesses_left <= 1} />
        </div>
      </div>

      <div className="p-5">
        {!myTurn ? (
          <div className="flex items-center gap-3 text-muted">
            <span className="size-2.5 animate-pulse rounded-full bg-gold" />
            {game.phase === "awaiting_answer" && game.current_turn_user_id === game.me.user_id
              ? `Waiting for ${selector ? displayName(selector) : "your picker"} to answer your question…`
              : game.phase === "awaiting_answer"
                ? `${currentPlayer ? displayName(currentPlayer) : "A player"} is waiting for an answer…`
                : `${currentPlayer ? displayName(currentPlayer) : "Another player"} is taking their turn…`}
          </div>
        ) : game.phase === "awaiting_answer" ? (
          <div className="flex items-center gap-3 text-muted">
            <span className="size-2.5 animate-pulse rounded-full bg-gold" />
            Waiting for {selector ? displayName(selector) : "your picker"} to answer your question…
          </div>
        ) : (
          <div>
            <div className="mb-4 flex items-center gap-2 font-display text-xl font-bold text-pitch uppercase">
              <Swords className="size-5" /> Your turn
            </div>
            <Tabs defaultValue="structured">
              <TabsList className="mb-4 flex-wrap">
                <TabsTrigger value="structured">Ask a question</TabsTrigger>
                {game.me.can_ask_free_text && <TabsTrigger value="free">In your own words</TabsTrigger>}
                <TabsTrigger value="guess">
                  <Target className="mr-1 inline size-3.5" /> Final guess
                </TabsTrigger>
              </TabsList>
              <TabsContent value="structured">
                {game.me.questions_left <= 0 ? (
                  <p className="text-sm text-muted">You&apos;ve used all your questions. Time to make a final guess!</p>
                ) : catalogue ? (
                  <StructuredQuestion
                    sessionId={game.id}
                    catalogue={catalogue}
                    pending={actions.ask.isPending}
                    onAsk={(template_code, param) => actions.ask.mutate({ template_code, param })}
                  />
                ) : (
                  <div className="h-24 animate-pulse rounded-xl bg-surface-3/60" />
                )}
              </TabsContent>
              {game.me.can_ask_free_text && (
                <TabsContent value="free">
                  <FreeTextQuestion
                    pending={actions.ask.isPending}
                    disabled={game.me.questions_left <= 0}
                    onAsk={(text) => actions.ask.mutateAsync({ text }).then(() => true, () => false)}
                  />
                </TabsContent>
              )}
              <TabsContent value="guess">
                <p className="mb-3 text-sm text-muted">
                  You have <strong className="text-fg">{game.me.guesses_left}</strong> final{" "}
                  {game.me.guesses_left === 1 ? "guess" : "guesses"} left. A wrong guess costs points; run out and you&apos;re out.
                </p>
                <PlayerSearch
                  endpoint={`/games/${game.id}/search`}
                  onPick={(p) => actions.guess.mutateAsync(p).then(() => undefined, () => undefined)}
                  pending={actions.guess.isPending}
                  actionLabel="Final guess"
                />
              </TabsContent>
            </Tabs>
          </div>
        )}
      </div>
    </section>
  );
}

function Counter({ label, value, danger }: { label: string; value: number; danger?: boolean }) {
  return (
    <div>
      <div className={cn("font-display text-3xl font-bold tabular-nums", danger && "text-danger")}>{value}</div>
      <div className="text-[11px] tracking-wider text-faint uppercase">{label}</div>
    </div>
  );
}

function YourPick({ game }: { game: GameState }) {
  const task = game.selection_task!;
  if (!task.footballer) return null;
  return (
    <section className="rounded-2xl border border-line bg-surface p-4">
      <h2 className="text-xs font-semibold tracking-widest text-faint uppercase">You picked for {displayName(task.target)}</h2>
      <div className="mt-1 font-display text-xl font-bold uppercase">{task.footballer.name}</div>
      <Dialog>
        <DialogTrigger asChild>
          <Button variant="link" size="sm" className="mt-1">
            View fact sheet
          </Button>
        </DialogTrigger>
        <DialogContent className="max-h-[85vh] overflow-auto">
          <DialogTitle className="sr-only">Fact sheet</DialogTitle>
          <FactSheetCard sheet={task.footballer} />
        </DialogContent>
      </Dialog>
    </section>
  );
}

function Finished({ game, meId, inRoom }: { game: GameState; meId: string; inRoom: boolean }) {
  const winner = game.results?.find((r) => r.is_winner);
  return (
    <section className="rounded-2xl border border-gold/40 bg-linear-to-b from-gold/8 to-surface p-6">
      <div className="text-xs font-semibold tracking-widest text-gold uppercase">
        {game.status === "abandoned" ? "Game abandoned" : "Final whistle"}
      </div>
      <h2 className="mt-1 font-display text-4xl font-extrabold uppercase">
        {winner ? (winner.user.id === meId ? "You win!" : `${displayName(winner.user)} wins!`) : "No winner this time"}
      </h2>
      {game.results && game.results.length > 0 && (
        <div className="mt-5">
          <ResultsTable results={game.results} meId={meId} />
        </div>
      )}
      <div className="mt-6 flex flex-wrap gap-2">
        {inRoom && (
          <Button asChild>
            <Link href={`/room/${game.room_id}`}>Back to lobby</Link>
          </Button>
        )}
        <Button asChild variant={inRoom ? "secondary" : "primary"}>
          <Link href="/play">{inRoom ? "Multiplayer" : "Play again"}</Link>
        </Button>
      </div>
    </section>
  );
}
