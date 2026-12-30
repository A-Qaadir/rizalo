"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  ReactNode,
} from "react";
import { useRouter } from "next/navigation";
import { Kbd } from "@/components/ui/Kbd";
import { cn } from "@/lib/cn";

type Command = {
  id: string;
  label: string;
  group: string;
  hint?: string;
  action: () => void;
  disabled?: boolean;
};

type Ctx = { open: () => void; close: () => void };
const PaletteCtx = createContext<Ctx>({ open: () => {}, close: () => {} });
export const useCommandPalette = () => useContext(PaletteCtx);

export function CommandPaletteProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [isOpen, setOpen] = useState(false);
  const [query, setQuery] = useState("");

  const commands: Command[] = useMemo(
    () => [
      { id: "nav.overview", group: "Navigate", label: "Workspace overview", action: () => router.push("/dashboard") },
      { id: "nav.projects", group: "Navigate", label: "Projects",           action: () => router.push("/dashboard/projects") },
      { id: "nav.login",    group: "Navigate", label: "Sign in",            action: () => router.push("/login") },
      { id: "act.register", group: "Actions",  label: "Register repository", hint: "needs Phase 4", action: () => {}, disabled: true },
      { id: "act.scan",     group: "Actions",  label: "Scan current revision", hint: "needs Phase 4", action: () => {}, disabled: true },
      { id: "act.investigate", group: "Actions", label: "Open investigation", hint: "needs Phase 5", action: () => {}, disabled: true },
      { id: "act.repair",   group: "Actions",  label: "Generate repair candidate", hint: "needs Phase 5", action: () => {}, disabled: true },
      { id: "help.docs",    group: "Help",     label: "Read the architecture review", action: () => router.push("/dashboard") },
    ],
    [router],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter((c) => c.label.toLowerCase().includes(q));
  }, [commands, query]);

  const close = useCallback(() => {
    setOpen(false);
    setQuery("");
  }, []);
  const open = useCallback(() => setOpen(true), []);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const isK = e.key === "k" || e.key === "K";
      if (isK && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        setOpen((v) => !v);
      }
      if (e.key === "Escape") close();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close]);

  return (
    <PaletteCtx.Provider value={{ open, close }}>
      {children}
      {isOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Command palette"
          className="fixed inset-0 z-50 flex items-start justify-center p-4 pt-[14vh] bg-[rgba(0,0,0,0.6)] backdrop-blur-sm"
          onClick={close}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-xl bg-[var(--rz-surface)] rz-hairline-strong rounded-md overflow-hidden shadow-[0_24px_60px_-20px_rgba(0,0,0,0.6)]"
          >
            <div className="flex items-center gap-2 px-3 h-11 border-b border-[var(--rz-border)]">
              <span className="text-[var(--rz-accent)]">⌕</span>
              <input
                autoFocus
                placeholder="Type to jump to a view or action…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                className="flex-1 bg-transparent outline-none text-[14px] text-[var(--rz-fg)] placeholder:text-[var(--rz-fg-subtle)]"
              />
              <Kbd>esc</Kbd>
            </div>

            <div className="max-h-[50vh] overflow-y-auto py-2">
              {filtered.length === 0 ? (
                <div className="px-4 py-6 text-center text-[13px] text-[var(--rz-fg-muted)]">
                  No matches. Phase 3 only exposes a handful of real commands.
                </div>
              ) : (
                Object.entries(groupBy(filtered, (c) => c.group)).map(([group, items]) => (
                  <div key={group} className="px-2 pb-2">
                    <div className="px-2 py-1.5 text-[10px] font-mono uppercase tracking-[0.12em] text-[var(--rz-fg-subtle)]">
                      {group}
                    </div>
                    <ul>
                      {items.map((c) => (
                        <li key={c.id}>
                          <button
                            disabled={c.disabled}
                            onClick={() => {
                              c.action();
                              close();
                            }}
                            className={cn(
                              "w-full flex items-center justify-between gap-3 px-2 h-9 rounded-sm text-[13px] text-left",
                              c.disabled
                                ? "text-[var(--rz-fg-subtle)] cursor-not-allowed"
                                : "text-[var(--rz-fg-dim)] hover:bg-[var(--rz-surface-2)] hover:text-[var(--rz-fg)]",
                            )}
                          >
                            <span>{c.label}</span>
                            {c.hint && (
                              <span className="text-[10px] font-mono text-[var(--rz-fg-subtle)]">
                                {c.hint}
                              </span>
                            )}
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))
              )}
            </div>

            <div className="px-3 h-8 border-t border-[var(--rz-border)] flex items-center justify-between text-[11px] text-[var(--rz-fg-subtle)]">
              <div className="flex items-center gap-2">
                <Kbd>↵</Kbd>
                <span>run</span>
                <Kbd>↑</Kbd>
                <Kbd>↓</Kbd>
                <span>move</span>
              </div>
              <span className="font-mono">rizalo · palette</span>
            </div>
          </div>
        </div>
      )}
    </PaletteCtx.Provider>
  );
}

function groupBy<T>(xs: T[], key: (x: T) => string): Record<string, T[]> {
  const out: Record<string, T[]> = {};
  for (const x of xs) {
    const k = key(x);
    (out[k] ||= []).push(x);
  }
  return out;
}
