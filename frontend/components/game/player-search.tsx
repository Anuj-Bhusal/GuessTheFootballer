"use client";

import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { get } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import type { PlayerSuggestion } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Footballer autocomplete. Suggestions come from a server endpoint that returns at most a few
 * names for a typed query: there is no way to browse the database.
 */
export function PlayerSearch({
  endpoint,
  onPick,
  disabled,
  pending,
  excludeIds,
  placeholder = "Type a footballer's name…",
  actionLabel = "Guess",
  autoFocus,
}: {
  endpoint: string;
  onPick: (player: PlayerSuggestion) => void | Promise<void>;
  disabled?: boolean;
  pending?: boolean;
  excludeIds?: ReadonlySet<string>;
  placeholder?: string;
  actionLabel?: string;
  autoFocus?: boolean;
}) {
  const [query, setQuery] = React.useState("");
  const [open, setOpen] = React.useState(false);
  const [active, setActive] = React.useState(0);
  const debounced = useDebounced(query.trim(), 180);
  const listId = React.useId();
  const inputRef = React.useRef<HTMLInputElement>(null);

  const { data: suggestions = [], isFetching } = useQuery({
    queryKey: ["player-search", endpoint, debounced.toLowerCase()],
    queryFn: ({ signal }) => get<PlayerSuggestion[]>(endpoint, { q: debounced, limit: 8 }, signal),
    enabled: debounced.length >= 2,
    staleTime: 60_000,
    placeholderData: (previous) => previous,
  });
  const visible = debounced.length >= 2 ? suggestions : [];

  async function pick(player: PlayerSuggestion | undefined) {
    if (!player || disabled || pending || excludeIds?.has(player.id)) return;
    setOpen(false);
    await onPick(player);
    setQuery("");
    setActive(0);
    inputRef.current?.focus();
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setOpen(true);
      setActive((i) => Math.min(i + 1, Math.max(visible.length - 1, 0)));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      void pick(visible[active]);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  }

  const showList = open && debounced.length >= 2;

  return (
    <div className="relative">
      <div className="flex gap-2">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-faint" />
          <input
            ref={inputRef}
            role="combobox"
            aria-expanded={showList}
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={showList && visible[active] ? `${listId}-${active}` : undefined}
            value={query}
            disabled={disabled}
            autoFocus={autoFocus}
            autoComplete="off"
            spellCheck={false}
            placeholder={placeholder}
            onChange={(e) => {
              setQuery(e.target.value);
              setOpen(true);
              setActive(0);
            }}
            onFocus={() => setOpen(true)}
            onBlur={() => setTimeout(() => setOpen(false), 120)}
            onKeyDown={onKeyDown}
            className="h-12 w-full rounded-xl border border-line-strong bg-surface-2 pr-10 pl-10 text-base text-fg outline-none placeholder:text-faint focus:border-pitch focus:ring-2 focus:ring-pitch/25 disabled:opacity-60"
          />
          {isFetching && (
            <span className="absolute top-1/2 right-3.5 size-4 -translate-y-1/2 animate-spin rounded-full border-2 border-muted border-r-transparent" />
          )}
        </div>
        <Button size="lg" onClick={() => void pick(visible[active])} disabled={disabled || !visible.length} loading={pending}>
          {actionLabel}
        </Button>
      </div>

      {showList && (
        <ul
          id={listId}
          role="listbox"
          className="absolute inset-x-0 top-full z-30 mt-2 max-h-80 overflow-auto rounded-xl border border-line-strong bg-surface-2 p-1.5 shadow-2xl"
        >
          {visible.length === 0 && !isFetching && (
            <li className="px-3 py-2.5 text-sm text-muted">No footballer found for &ldquo;{debounced}&rdquo;.</li>
          )}
          {visible.map((player, index) => {
            const used = excludeIds?.has(player.id);
            return (
              <li
                key={player.id}
                id={`${listId}-${index}`}
                role="option"
                aria-selected={index === active}
                aria-disabled={used}
                onMouseDown={(e) => e.preventDefault()}
                onMouseEnter={() => setActive(index)}
                onClick={() => void pick(player)}
                className={cn(
                  "flex cursor-pointer items-center justify-between gap-3 rounded-lg px-3 py-2.5",
                  index === active && "bg-surface-3",
                  used && "cursor-not-allowed opacity-50",
                )}
              >
                <div className="min-w-0">
                  <div className="truncate font-semibold">{player.name}</div>
                  <div className="truncate text-xs text-muted">
                    {[player.nationality, player.position, player.birth_year ? `b. ${player.birth_year}` : null]
                      .filter(Boolean)
                      .join(" · ")}
                    {player.matched_alias && <span className="text-faint"> · also known as {player.matched_alias}</span>}
                  </div>
                </div>
                {used && <span className="shrink-0 text-xs text-muted">Already guessed</span>}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
