"use client";

// The signed-in half of the site header. It is loaded lazily (see header-session.tsx), so
// anonymous visitors on the public pages never download the menu, avatar icons or socket status.

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { useQueryClient } from "@tanstack/react-query";
import { BarChart3, CalendarDays, LogIn, LogOut, Menu, Settings, Swords, Trophy, User, UserPlus } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Avatar } from "@/components/avatar";
import { post } from "@/lib/api";
import { realtime, useRealtime } from "@/lib/realtime";
import type { Me } from "@/lib/types";
import { cn, displayName } from "@/lib/utils";

const NAV = [
  { href: "/daily", label: "Daily", icon: CalendarDays },
  { href: "/play", label: "Multiplayer", icon: Swords },
  { href: "/leaderboard", label: "Leaderboard", icon: Trophy },
];

export default function HeaderAccount({ me }: { me: Me }) {
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const status = useRealtime((s) => s.status);

  async function signOut() {
    try {
      await post("/auth/logout");
    } finally {
      realtime.stop();
      queryClient.clear();
      // A full page load, not router.push: it also drops the client router's cache of the
      // signed-in player's pages and every query cached for them.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- deliberate hard navigation
      window.location.assign("/");
    }
  }

  return (
    <>
      <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
        {NAV.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(`${href}/`);
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold transition-colors",
                active ? "bg-surface-2 text-fg" : "text-muted hover:text-fg",
              )}
            >
              <Icon className="size-4" />
              {label}
            </Link>
          );
        })}
      </nav>
      <div className="ml-auto flex items-center gap-3">
        {me.is_guest && (
          <Link
            href={`/register?next=${encodeURIComponent(pathname)}`}
            className="hidden h-8 items-center rounded-xl bg-pitch px-3 text-sm font-semibold text-pitch-fg hover:bg-[#45e08d] sm:inline-flex"
          >
            Save progress
          </Link>
        )}
        <span
          title={status === "open" ? "Live connection" : "Reconnecting…"}
          className={cn("size-2 rounded-full", status === "open" ? "bg-pitch" : "animate-pulse bg-gold")}
        />
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild>
            <button className="flex items-center gap-2 rounded-xl py-1 pr-2 pl-1 hover:bg-surface-2" aria-label="Account menu">
              <Avatar preset={me.profile.avatar_preset} color={me.profile.avatar_color} size="sm" />
              <span className="hidden max-w-32 truncate text-sm font-semibold sm:block">
                {displayName({ display_name: me.profile.display_name, username: me.username })}
              </span>
              <Menu className="size-4 text-muted md:hidden" />
            </button>
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content
              align="end"
              sideOffset={8}
              className="z-50 min-w-52 rounded-xl border border-line-strong bg-surface-2 p-1.5 shadow-2xl data-[state=open]:animate-rise"
            >
              <div className="px-2.5 py-2 text-xs text-muted">{me.is_guest ? "Playing as a guest" : `@${me.username}`}</div>
              {me.is_guest && (
                <>
                  <MenuLink href={`/register?next=${encodeURIComponent(pathname)}`}>
                    <UserPlus /> Create account
                  </MenuLink>
                  <MenuLink href={`/login?next=${encodeURIComponent(pathname)}`}>
                    <LogIn /> Sign in
                  </MenuLink>
                  <DropdownMenu.Separator className="my-1 h-px bg-line" />
                </>
              )}
              {NAV.map(({ href, label, icon: Icon }) => (
                <MenuLink key={href} href={href} className="md:hidden">
                  <Icon /> {label}
                </MenuLink>
              ))}
              <MenuLink href="/dashboard">
                <BarChart3 /> Dashboard
              </MenuLink>
              <MenuLink href="/profile">
                <User /> Profile &amp; stats
              </MenuLink>
              <MenuLink href="/settings">
                <Settings /> Settings
              </MenuLink>
              {/* A guest has nothing to sign back in with, so "sign out" would only lose their games. */}
              {!me.is_guest && (
                <>
                  <DropdownMenu.Separator className="my-1 h-px bg-line" />
                  <DropdownMenu.Item
                    onSelect={() => void signOut()}
                    className="flex cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-danger outline-none data-highlighted:bg-danger/10 [&_svg]:size-4"
                  >
                    <LogOut /> Sign out
                  </DropdownMenu.Item>
                </>
              )}
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      </div>
    </>
  );
}

function MenuLink({ href, children, className }: { href: string; children: React.ReactNode; className?: string }) {
  return (
    <DropdownMenu.Item asChild>
      <Link
        href={href}
        className={cn(
          "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm outline-none data-highlighted:bg-surface-3 [&_svg]:size-4 [&_svg]:text-muted",
          className,
        )}
      >
        {children}
      </Link>
    </DropdownMenu.Item>
  );
}
