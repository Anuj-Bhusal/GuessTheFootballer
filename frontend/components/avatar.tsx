import { Award, Flag, Footprints, Hand, Megaphone, Shirt, Star, Trophy, Volleyball } from "lucide-react";
import { cn } from "@/lib/utils";

const PRESET_ICONS = {
  ball: Volleyball,
  boot: Footprints,
  whistle: Megaphone,
  glove: Hand,
  shirt: Shirt,
  trophy: Trophy,
  star: Star,
  flag: Flag,
} as const;

export const AVATAR_PRESETS = Object.keys(PRESET_ICONS) as (keyof typeof PRESET_ICONS)[];

export function Avatar({
  preset,
  color,
  size = "md",
  className,
}: {
  preset?: string | null;
  color?: string | null;
  size?: "sm" | "md" | "lg" | "xl";
  className?: string;
}) {
  const Icon = PRESET_ICONS[(preset ?? "ball") as keyof typeof PRESET_ICONS] ?? Award;
  const tint = color && /^#[0-9a-f]{6}$/i.test(color) ? color : "#2fd27a";
  const sizes = { sm: "size-7 [&_svg]:size-3.5", md: "size-9 [&_svg]:size-4", lg: "size-12 [&_svg]:size-6", xl: "size-20 [&_svg]:size-10" };
  return (
    <span
      aria-hidden
      className={cn("inline-flex shrink-0 items-center justify-center rounded-full ring-2 ring-bg", sizes[size], className)}
      style={{ backgroundColor: `${tint}26`, color: tint, boxShadow: `inset 0 0 0 1px ${tint}55` }}
    >
      <Icon />
    </span>
  );
}
