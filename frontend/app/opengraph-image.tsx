import { ImageResponse } from "next/og";
import { getDictionary } from "@/lib/i18n/dictionary";

export const alt = getDictionary().common.ogImageAlt;
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

// Generic social card for every page. It contains no game data.
export default function OpenGraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: 72,
          background: "radial-gradient(circle at 50% -10%, #134d2f 0%, #060910 60%)",
          color: "#e9eff8",
          fontFamily: "sans-serif",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
          <div
            style={{
              width: 72,
              height: 72,
              borderRadius: 20,
              border: "3px solid #2fd27a",
              background: "#0f2a1c",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontSize: 44,
              fontWeight: 800,
            }}
          >
            ?
          </div>
          <div style={{ display: "flex", fontSize: 34, fontWeight: 700, letterSpacing: 2, textTransform: "uppercase" }}>
            <span>Guess the</span>
            <span style={{ color: "#2fd27a", marginLeft: 12 }}>Footballer</span>
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column" }}>
          <div style={{ fontSize: 96, fontWeight: 800, lineHeight: 1, textTransform: "uppercase" }}>Who&apos;s the footballer?</div>
          <div style={{ marginTop: 28, fontSize: 36, color: "#8b98ae" }}>
            A new mystery player every day · live multiplayer with friends
          </div>
        </div>
        <div style={{ display: "flex", gap: 14 }}>
          {["#7d93c4", "#6fb3ff", "#f6c344", "#ff9142", "#ff5d3d", "#2fd27a"].map((color) => (
            <div key={color} style={{ width: 120, height: 14, borderRadius: 7, background: color }} />
          ))}
        </div>
      </div>
    ),
    size,
  );
}
