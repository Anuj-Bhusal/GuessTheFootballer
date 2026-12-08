"use client";

import { useQuery } from "@tanstack/react-query";
import { MessageSquareText, Search, Send } from "lucide-react";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { get } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import type { Option, QuestionTemplate, TemplateCatalogue } from "@/lib/types";
import { cn } from "@/lib/utils";

const GROUP_LABEL: Record<string, string> = {
  identity: "Identity",
  position: "Position",
  career: "Career",
  status: "Status",
  international: "International",
  honours: "Honours",
};

const LOOKUP_KINDS = new Set(["country", "club", "league", "trophy"]);
const NUMBER_RANGES: Record<string, { min: number; max: number; step: number; placeholder: string }> = {
  year: { min: 1850, max: 2030, step: 1, placeholder: "e.g. 1990" },
  decade: { min: 1850, max: 2030, step: 10, placeholder: "e.g. 1980" },
  height: { min: 140, max: 220, step: 1, placeholder: "cm, e.g. 185" },
  caps: { min: 0, max: 250, step: 1, placeholder: "e.g. 50" },
};

type Param = { value: string | number; label: string } | null;

export function StructuredQuestion({
  sessionId,
  catalogue,
  disabled,
  pending,
  onAsk,
}: {
  sessionId: string;
  catalogue: TemplateCatalogue;
  disabled?: boolean;
  pending?: boolean;
  onAsk: (templateCode: string, param: string | number | null) => void;
}) {
  const groups = React.useMemo(() => [...new Set(catalogue.templates.map((t) => t.group))], [catalogue.templates]);
  const [group, setGroup] = React.useState(groups[0] ?? "identity");
  const [template, setTemplate] = React.useState<QuestionTemplate | null>(null);
  const [param, setParam] = React.useState<Param>(null);

  const choose = (next: QuestionTemplate) => {
    setTemplate(next);
    setParam(null);
  };

  const preview = template ? template.text.replace("{value}", param?.label ?? "…") : null;
  const ready = template && (!template.param || param);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-1.5">
        {groups.map((g) => (
          <button
            key={g}
            type="button"
            onClick={() => {
              setGroup(g);
              setTemplate(null);
              setParam(null);
            }}
            className={cn(
              "rounded-lg px-3 py-1.5 text-sm font-semibold transition-colors",
              group === g ? "bg-surface-3 text-fg ring-1 ring-line-strong" : "text-muted hover:text-fg",
            )}
          >
            {GROUP_LABEL[g] ?? g}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        {catalogue.templates
          .filter((t) => t.group === group)
          .map((t) => (
            <button
              key={t.code}
              type="button"
              onClick={() => choose(t)}
              className={cn(
                "rounded-xl px-3 py-2 text-sm ring-1 ring-inset transition-colors",
                template?.code === t.code ? "bg-pitch/15 text-pitch ring-pitch/50" : "bg-surface-2 text-fg ring-line-strong hover:ring-faint",
              )}
            >
              {t.label}
            </button>
          ))}
      </div>

      {template?.param && (
        <ParamInput
          key={template.code}
          kind={template.param}
          sessionId={sessionId}
          staticOptions={catalogue.options[template.param]}
          value={param}
          onChange={setParam}
        />
      )}

      {template && (
        <div className="flex flex-col gap-3 rounded-xl border border-line bg-surface-2 p-3.5 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm">
            <span className="text-faint">Question: </span>
            <span className="font-semibold">{preview}</span>
          </p>
          <Button onClick={() => template && onAsk(template.code, param?.value ?? null)} disabled={disabled || !ready} loading={pending}>
            <Send /> Ask
          </Button>
        </div>
      )}
    </div>
  );
}

function ParamInput({
  kind,
  sessionId,
  staticOptions,
  value,
  onChange,
}: {
  kind: string;
  sessionId: string;
  staticOptions?: Option[];
  value: Param;
  onChange: (value: Param) => void;
}) {
  if (staticOptions?.length) {
    return (
      <div className="flex flex-wrap gap-2">
        {staticOptions.map((option) => (
          <button
            key={option.value}
            type="button"
            onClick={() => onChange({ value: option.value, label: option.label })}
            className={cn(
              "rounded-lg px-2.5 py-1.5 text-sm ring-1 ring-inset",
              value?.value === option.value ? "bg-gold/15 text-gold ring-gold/50" : "text-muted ring-line-strong hover:text-fg",
            )}
          >
            {option.label}
          </button>
        ))}
      </div>
    );
  }
  if (LOOKUP_KINDS.has(kind)) return <LookupInput kind={kind} sessionId={sessionId} value={value} onChange={onChange} />;
  const range = NUMBER_RANGES[kind];
  if (range) {
    return (
      <NumberParam
        range={range}
        kind={kind}
        onChange={(n) => onChange(n === null ? null : { value: n, label: String(n) })}
      />
    );
  }
  return null;
}

function NumberParam({
  range,
  kind,
  onChange,
}: {
  range: { min: number; max: number; step: number; placeholder: string };
  kind: string;
  onChange: (value: number | null) => void;
}) {
  const [text, setText] = React.useState("");
  const number = Number(text);
  const valid =
    text !== "" && Number.isInteger(number) && number >= range.min && number <= range.max && (kind !== "decade" || number % 10 === 0);
  return (
    <div className="space-y-1">
      <Input
        inputMode="numeric"
        value={text}
        placeholder={range.placeholder}
        className="max-w-48"
        aria-invalid={text !== "" && !valid}
        onChange={(e) => {
          const next = e.target.value.replace(/[^\d]/g, "").slice(0, 4);
          setText(next);
          const n = Number(next);
          const ok = next !== "" && n >= range.min && n <= range.max && (kind !== "decade" || n % 10 === 0);
          onChange(ok ? n : null);
        }}
      />
      {text !== "" && !valid && (
        <p className="text-xs text-danger">
          Enter {kind === "decade" ? "a decade like 1990" : `a number from ${range.min} to ${range.max}`}.
        </p>
      )}
    </div>
  );
}

function LookupInput({ kind, sessionId, value, onChange }: { kind: string; sessionId: string; value: Param; onChange: (value: Param) => void }) {
  const [query, setQuery] = React.useState("");
  const debounced = useDebounced(query.trim(), 200);
  const { data = [], isFetching } = useQuery({
    queryKey: ["options", sessionId, kind, debounced.toLowerCase()],
    queryFn: ({ signal }) => get<Option[]>(`/games/${sessionId}/options/${kind}`, { q: debounced }, signal),
    enabled: debounced.length >= 2,
    staleTime: 5 * 60_000,
  });
  const noun = { country: "country", club: "club", league: "league", trophy: "award" }[kind] ?? kind;
  return (
    <div className="space-y-2">
      <div className="relative">
        <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-faint" />
        <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={`Search for a ${noun}…`} className="pl-9" />
      </div>
      {debounced.length >= 2 && (
        <div className="flex flex-wrap gap-2">
          {data.map((option) => (
            <button
              key={option.value}
              type="button"
              onClick={() => onChange({ value: option.value, label: option.label })}
              className={cn(
                "rounded-lg px-2.5 py-1.5 text-left text-sm ring-1 ring-inset",
                value?.value === option.value ? "bg-gold/15 text-gold ring-gold/50" : "text-fg ring-line-strong hover:ring-faint",
              )}
            >
              {option.label}
              {option.detail && <span className="ml-1.5 text-xs text-faint">{option.detail}</span>}
            </button>
          ))}
          {!isFetching && data.length === 0 && <span className="text-sm text-muted">No {noun} found.</span>}
        </div>
      )}
    </div>
  );
}

export function FreeTextQuestion({
  disabled,
  pending,
  onAsk,
}: {
  disabled?: boolean;
  pending?: boolean;
  onAsk: (text: string) => Promise<boolean>;
}) {
  const [text, setText] = React.useState("");
  const trimmed = text.trim();
  return (
    <form
      className="space-y-3"
      onSubmit={async (e) => {
        e.preventDefault();
        if (trimmed.length >= 3 && (await onAsk(trimmed))) setText("");
      }}
    >
      <div className="flex items-start gap-2 rounded-xl border border-info/30 bg-info/5 p-3 text-sm text-muted">
        <MessageSquareText className="mt-0.5 size-4 shrink-0 text-info" />
        The player who picked your footballer answers Yes, No or Unknown. Ask about facts, not for the name.
      </div>
      <Textarea
        value={text}
        maxLength={280}
        onChange={(e) => setText(e.target.value)}
        placeholder="e.g. Did they ever score in a World Cup final?"
        disabled={disabled}
      />
      <div className="flex items-center justify-between">
        <span className="text-xs text-faint tabular-nums">{trimmed.length}/280</span>
        <Button type="submit" disabled={disabled || trimmed.length < 3} loading={pending}>
          <Send /> Ask
        </Button>
      </div>
    </form>
  );
}
