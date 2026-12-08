"use client";

// Last-resort error page for failures in the root layout itself. It must render its own
// <html> and <body>, and it is served with a 500 status.
export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="en">
      <body style={{ margin: 0, background: "#060910", color: "#e9eff8", fontFamily: "system-ui, sans-serif" }}>
        <main style={{ minHeight: "100vh", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 16, padding: 24, textAlign: "center" }}>
          <h1 style={{ fontSize: 32, margin: 0, textTransform: "uppercase" }}>Something went wrong</h1>
          <p style={{ color: "#8b98ae", maxWidth: 420 }}>An unexpected error occurred. Please try again in a moment.</p>
          <button
            type="button"
            onClick={reset}
            style={{ background: "#2fd27a", color: "#03140a", border: 0, borderRadius: 12, padding: "10px 18px", fontWeight: 700, cursor: "pointer" }}
          >
            Try again
          </button>
        </main>
      </body>
    </html>
  );
}
