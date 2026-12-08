import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { GuessRow } from "@/components/daily/guess-row";
import type { DailyGuess } from "@/lib/types";

const guess: DailyGuess = {
  guess_number: 3,
  player_id: "p1",
  name: "Example Player",
  similarity: 0.71,
  rank: 42,
  temperature: "hot",
  is_correct: false,
  created_at: "2026-12-08T10:00:00Z",
  attributes: [
    { key: "position", label: "Position", status: "close", hint: "Same area of the pitch" },
    { key: "era", label: "Era", status: "close", hint: null, direction: "later" },
    { key: "honours", label: "Honours", status: "unknown", hint: null },
  ],
};

describe("GuessRow", () => {
  it("shows rank, temperature and attribute feedback", () => {
    render(
      <ul>
        <GuessRow guess={guess} poolSize={800} />
      </ul>,
    );
    expect(screen.getByText("Example Player")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getByText("Hot")).toBeInTheDocument();
    expect(screen.getByText("Position")).toBeInTheDocument();
    expect(screen.getByText(/Same area of the pitch/)).toBeInTheDocument();
    expect(screen.getByLabelText("the answer played later")).toBeInTheDocument();
    expect(screen.getByText("Honours")).toBeInTheDocument();
  });
});
