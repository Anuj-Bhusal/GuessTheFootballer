import type { FactSheet } from "@/lib/types";

/** Fact sheet for a footballer the viewer is allowed to see (their own pick, or after the game). */
export function FactSheetCard({ sheet, compact }: { sheet: FactSheet; compact?: boolean }) {
  const facts: [string, React.ReactNode][] = [];
  if (sheet.born) facts.push(["Born", [sheet.born, sheet.birth_place].filter(Boolean).join(" · ")]);
  if (sheet.nationalities.length) facts.push(["Nationality", sheet.nationalities.join(", ")]);
  if (sheet.positions.length) facts.push(["Positions", sheet.positions.join(", ")]);
  if (sheet.playing_status) facts.push(["Status", sheet.deceased ? `${sheet.playing_status} (deceased)` : sheet.playing_status]);
  if (sheet.height_cm) facts.push(["Height", `${sheet.height_cm} cm`]);
  if (sheet.preferred_foot) facts.push(["Foot", sheet.preferred_foot]);

  return (
    <div className="space-y-4 text-sm">
      <div>
        <div className="font-display text-2xl font-extrabold uppercase">{sheet.name}</div>
        {sheet.full_name && sheet.full_name !== sheet.name && <div className="text-xs text-faint">{sheet.full_name}</div>}
        {sheet.description && <p className="mt-1 text-muted">{sheet.description}</p>}
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
        {facts.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-faint">{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {sheet.clubs.length > 0 && (
        <div>
          <div className="mb-1.5 text-xs font-semibold tracking-wider text-faint uppercase">Clubs</div>
          <ul className={compact ? "max-h-40 space-y-1 overflow-auto pr-1" : "space-y-1"}>
            {sheet.clubs.map((spell, index) => (
              <li key={`${spell.club}-${index}`} className="flex justify-between gap-3">
                <span className="truncate">
                  {spell.club}
                  {spell.loan && <span className="text-faint"> (loan)</span>}
                  {spell.youth && <span className="text-faint"> (youth)</span>}
                </span>
                <span className="shrink-0 text-faint tabular-nums">{spell.years}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {sheet.national_teams.length > 0 && (
        <div>
          <div className="mb-1.5 text-xs font-semibold tracking-wider text-faint uppercase">National teams</div>
          <ul className="space-y-1">
            {sheet.national_teams.map((team) => (
              <li key={team.team} className="flex justify-between gap-3">
                <span className="truncate">{team.team}</span>
                <span className="shrink-0 text-faint tabular-nums">
                  {team.caps != null ? `${team.caps} caps` : ""}
                  {team.goals != null ? ` · ${team.goals} goals` : ""} {team.years}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {sheet.awards.length > 0 && (
        <div>
          <div className="mb-1.5 text-xs font-semibold tracking-wider text-faint uppercase">Individual awards</div>
          <p>{sheet.awards.join(", ")}</p>
        </div>
      )}
      {sheet.biography && !compact && <p className="leading-relaxed text-muted">{sheet.biography}</p>}
      <p className="text-xs text-faint">
        {sheet.source_note ?? "Facts from Wikidata / Wikipedia."} Missing facts are unknown, not &ldquo;no&rdquo;.
      </p>
    </div>
  );
}
