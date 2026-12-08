import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { PlayerSearch } from "@/components/game/player-search";

const SUGGESTIONS = [
  { id: "a", name: "Alpha Striker", birth_year: 1990, nationality: "Spain", position: "Centre-forward" },
  { id: "b", name: "Beta Keeper", birth_year: 1985, nationality: "Italy", position: "Goalkeeper" },
];

function renderSearch(onPick: (p: { id: string }) => void, excludeIds?: Set<string>) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <PlayerSearch endpoint="/daily/search" onPick={onPick} excludeIds={excludeIds} />
    </QueryClientProvider>,
  );
}

describe("PlayerSearch", () => {
  it("queries the server and picks with the keyboard", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(SUGGESTIONS), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const onPick = vi.fn();
    renderSearch(onPick);

    const input = screen.getByRole("combobox");
    await userEvent.type(input, "al");
    await screen.findByText("Alpha Striker");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/daily/search?q=al&limit=8");

    await userEvent.keyboard("{ArrowDown}{Enter}");
    await waitFor(() => expect(onPick).toHaveBeenCalledWith(SUGGESTIONS[1]));
  });

  it("does not search for a single character and blocks repeated guesses", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(SUGGESTIONS), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const onPick = vi.fn();
    renderSearch(onPick, new Set(["a"]));

    const input = screen.getByRole("combobox");
    await userEvent.type(input, "a");
    await new Promise((r) => setTimeout(r, 300));
    expect(fetchMock).not.toHaveBeenCalled();

    await userEvent.type(input, "l");
    await screen.findByText("Already guessed");
    await userEvent.keyboard("{Enter}");
    expect(onPick).not.toHaveBeenCalled();
  });
});
