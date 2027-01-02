"use client";

/**
 * Register-a-repository modal. POSTs /repositories with the backend's
 * real schema (slug / display_name / url). Shows the envelope error
 * message on validation failures so the user sees exactly what the
 * backend rejected.
 */

import { useEffect, useRef, useState } from "react";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { ApiError, createRepository } from "@/lib/api";
import { useTenantHeaders } from "@/lib/useAuth";

type Props = {
  onClose: () => void;
  onCreated: () => void;
};

export function RegisterRepositoryModal({ onClose, onCreated }: Props) {
  const headers = useTenantHeaders();
  const [url, setUrl] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [slug, setSlug] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const firstInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    firstInput.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !submitting) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, submitting]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await createRepository(
        { slug: slug.trim(), display_name: displayName.trim(), url: url.trim() },
        { headers },
      );
      onCreated();
    } catch (e) {
      const msg =
        e instanceof ApiError
          ? `${e.code ?? "error"}: ${e.message}`
          : e instanceof Error
            ? e.message
            : String(e);
      setError(msg);
      setSubmitting(false);
    }
  }

  // Auto-fill slug from display name as the user types (but don't
  // fight a slug the user has edited).
  const [slugTouched, setSlugTouched] = useState(false);
  function onDisplayNameChange(v: string) {
    setDisplayName(v);
    if (!slugTouched) {
      setSlug(v.toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-+|-+$/g, ""));
    }
  }

  return (
    <div
      className="fixed inset-0 z-40 flex items-start justify-center bg-black/60 p-6 pt-24"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && !submitting) onClose();
      }}
      role="dialog"
      aria-modal="true"
      aria-label="Register repository"
    >
      <form
        onSubmit={submit}
        className="w-full max-w-md bg-[var(--rz-surface)] rz-hairline rounded-md p-5 flex flex-col gap-3"
      >
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold">Register repository</h3>
          <Badge tone="neutral" mono>
            no code runs yet
          </Badge>
        </div>
        <p className="text-[12px] text-[var(--rz-fg-muted)]">
          The repository is recorded in the database. Scanning, cloning, and
          test runs are explicit opt-in actions per{" "}
          <span className="font-mono">CLAUDE.md §4</span>.
        </p>

        <label className="flex flex-col gap-1 text-[12px]">
          <span className="text-[var(--rz-fg-muted)]">Display name</span>
          <input
            ref={firstInput}
            value={displayName}
            onChange={(e) => onDisplayNameChange(e.target.value)}
            placeholder="My API Service"
            required
            minLength={1}
            maxLength={255}
            className="bg-[var(--rz-surface-2)] rz-hairline rounded-sm px-2 py-1.5 text-sm outline-none focus:border-[var(--rz-accent)]"
          />
        </label>

        <label className="flex flex-col gap-1 text-[12px]">
          <span className="text-[var(--rz-fg-muted)]">
            Slug{" "}
            <span className="text-[var(--rz-fg-subtle)] font-mono">
              (a-z 0-9 -)
            </span>
          </span>
          <input
            value={slug}
            onChange={(e) => {
              setSlugTouched(true);
              setSlug(e.target.value);
            }}
            placeholder="my-api"
            required
            minLength={2}
            maxLength={64}
            pattern="[a-z0-9-]+"
            className="bg-[var(--rz-surface-2)] rz-hairline rounded-sm px-2 py-1.5 text-sm font-mono outline-none focus:border-[var(--rz-accent)]"
          />
        </label>

        <label className="flex flex-col gap-1 text-[12px]">
          <span className="text-[var(--rz-fg-muted)]">
            URL{" "}
            <span className="text-[var(--rz-fg-subtle)] font-mono">
              (https:// or git@)
            </span>
          </span>
          <input
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://github.com/owner/repo.git"
            required
            minLength={10}
            maxLength={1024}
            className="bg-[var(--rz-surface-2)] rz-hairline rounded-sm px-2 py-1.5 text-sm font-mono outline-none focus:border-[var(--rz-accent)]"
          />
        </label>

        {error && (
          <div className="text-[12px] text-red-400 font-mono">{error}</div>
        )}

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            className="px-3 py-1.5 text-[12px] rounded-sm text-[var(--rz-fg-muted)] hover:text-[var(--rz-fg)] disabled:opacity-50"
          >
            Cancel
          </button>
          <Button type="submit" disabled={submitting}>
            {submitting ? "Registering…" : "Register"}
          </Button>
        </div>
      </form>
    </div>
  );
}
