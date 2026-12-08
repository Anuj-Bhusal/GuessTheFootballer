/** Visually hidden live region: screen readers announce `message` whenever it changes. */
export function LiveRegion({ message, assertive }: { message: string | null; assertive?: boolean }) {
  return (
    <div className="sr-only" role={assertive ? "alert" : "status"} aria-live={assertive ? "assertive" : "polite"} aria-atomic>
      {message}
    </div>
  );
}
