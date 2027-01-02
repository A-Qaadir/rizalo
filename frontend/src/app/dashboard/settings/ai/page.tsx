"use client";

/**
 * AI Settings page — BYOK + per-tenant budget.
 *
 * Ships the UI for PR #38's backend contract:
 *   - PUT /tenants/me/ai-credentials with a plaintext Anthropic key;
 *     response carries fingerprint only (sk-a…xyz9).
 *   - DELETE /tenants/me/ai-credentials/{id} to revoke.
 *   - GET /tenants/me/ai-budget → daily_usd / used_usd_24h / max.
 *   - PUT /tenants/me/ai-budget to set a new daily limit (silently
 *     clamped to [0, platform_max]).
 *
 * The plaintext key is NEVER stored in component state longer than
 * the submit cycle — on success the field is cleared, and the only
 * persisted display is the fingerprint.
 */

import { useEffect, useState } from "react";

import { Topbar } from "@/components/layout/Topbar";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import {
  type AIBudget,
  type AICredential,
  ApiError,
  deleteAICredential,
  getAIBudget,
  listAICredentials,
  setAIBudget,
  setAICredential,
} from "@/lib/api";
import { useTenantHeaders } from "@/lib/useAuth";

type Leaf<T> =
  | { kind: "loading" }
  | { kind: "ok"; value: T }
  | { kind: "error"; message: string };

export default function AISettingsPage() {
  const headers = useTenantHeaders();
  const [creds, setCreds] = useState<Leaf<AICredential[]>>({ kind: "loading" });
  const [budget, setBudget] = useState<Leaf<AIBudget>>({ kind: "loading" });
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    async function load() {
      try {
        const [c, b] = await Promise.all([
          listAICredentials({ headers, signal: controller.signal }),
          getAIBudget({ headers, signal: controller.signal }),
        ]);
        if (!cancelled) {
          setCreds({ kind: "ok", value: c.credentials });
          setBudget({ kind: "ok", value: b });
        }
      } catch (e) {
        if (cancelled || (e instanceof Error && e.name === "AbortError"))
          return;
        const msg =
          e instanceof ApiError ? e.message : e instanceof Error ? e.message : "error";
        setCreds({ kind: "error", message: msg });
        setBudget({ kind: "error", message: msg });
      }
    }
    load();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [headers, revision]);

  const refresh = () => setRevision((n) => n + 1);

  return (
    <>
      <Topbar
        title="AI settings"
        subtitle="bring your own key"
        trail={["a-qaadir", "personal", "settings", "ai"]}
      />
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-3xl mx-auto p-6 flex flex-col gap-5">
          <CredentialPanel
            state={creds}
            headers={headers}
            onChanged={refresh}
          />
          <BudgetPanel state={budget} headers={headers} onChanged={refresh} />

          <p className="text-[11px] font-mono text-[var(--rz-fg-subtle)]">
            Your key is encrypted at rest with Fernet under the platform KEK
            (AI_CREDENTIALS_ENCRYPTION_KEY). Only the fingerprint is ever
            returned by any endpoint. See{" "}
            <span className="underline">ADR-0009</span> and{" "}
            <span className="underline">SECURITY.md §Supply chain</span>.
          </p>
        </div>
      </main>
    </>
  );
}

/* ---- credential panel --------------------------------------------- */

function CredentialPanel({
  state,
  headers,
  onChanged,
}: {
  state: Leaf<AICredential[]>;
  headers: Record<string, string>;
  onChanged: () => void;
}) {
  const [key, setKey] = useState("");
  const [label, setLabel] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await setAICredential(
        { plaintext_key: key, label: label.trim() || "Default" },
        { headers },
      );
      // IMMEDIATELY clear the plaintext from local state — the
      // fingerprint will show up on the next refresh.
      setKey("");
      setLabel("");
      onChanged();
    } catch (e) {
      setError(
        e instanceof ApiError
          ? `${e.code ?? "error"}: ${e.message}`
          : e instanceof Error
            ? e.message
            : String(e),
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function revoke(id: string) {
    try {
      await deleteAICredential(id, { headers });
      onChanged();
    } catch (e) {
      setError(
        e instanceof ApiError
          ? `${e.code ?? "error"}: ${e.message}`
          : e instanceof Error
            ? e.message
            : String(e),
      );
    }
  }

  const credentials = state.kind === "ok" ? state.value : [];

  return (
    <Card>
      <CardHeader>
        <CardTitle>Anthropic API key</CardTitle>
      </CardHeader>
      <CardBody>
        {state.kind === "loading" && (
          <p className="text-sm text-[var(--rz-fg-muted)]">Loading…</p>
        )}
        {state.kind === "error" && (
          <p className="text-sm text-red-400">
            {state.message}
          </p>
        )}

        {state.kind === "ok" && credentials.length > 0 && (
          <ul className="divide-y divide-[var(--rz-border)] mb-4">
            {credentials.map((c) => (
              <li
                key={c.id}
                className="py-3 flex items-center justify-between"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm">
                      {c.key_fingerprint}
                    </span>
                    <Badge tone="neutral" mono>
                      {c.provider}
                    </Badge>
                    {c.label && (
                      <span className="text-[11px] text-[var(--rz-fg-muted)]">
                        {c.label}
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 text-[11px] font-mono text-[var(--rz-fg-subtle)]">
                    added {new Date(c.created_at).toLocaleString()}
                    {c.last_used_at &&
                      ` · last used ${new Date(c.last_used_at).toLocaleString()}`}
                  </p>
                </div>
                <button
                  onClick={() => revoke(c.id)}
                  className="text-[11px] text-red-400 hover:text-red-300 font-mono"
                >
                  revoke
                </button>
              </li>
            ))}
          </ul>
        )}

        <form onSubmit={submit} className="flex flex-col gap-3">
          <label className="flex flex-col gap-1 text-[12px]">
            <span className="text-[var(--rz-fg-muted)]">
              {credentials.length === 0
                ? "Paste your Anthropic key"
                : "Rotate (replaces the existing key)"}
            </span>
            <input
              type="password"
              autoComplete="off"
              value={key}
              onChange={(e) => setKey(e.target.value)}
              placeholder="sk-ant-api03-…"
              required
              minLength={40}
              maxLength={512}
              className="bg-[var(--rz-surface-2)] rz-hairline rounded-sm px-2 py-1.5 text-sm font-mono outline-none focus:border-[var(--rz-accent)]"
            />
            <span className="text-[10px] text-[var(--rz-fg-subtle)]">
              Get one at{" "}
              <a
                href="https://console.anthropic.com/settings/keys"
                target="_blank"
                rel="noreferrer noopener"
                className="underline hover:text-[var(--rz-fg)]"
              >
                console.anthropic.com/settings/keys
              </a>
              . It is encrypted immediately and never displayed again.
            </span>
          </label>

          <label className="flex flex-col gap-1 text-[12px]">
            <span className="text-[var(--rz-fg-muted)]">
              Label <span className="text-[var(--rz-fg-subtle)]">(optional)</span>
            </span>
            <input
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="Personal / CI / Production"
              maxLength={128}
              className="bg-[var(--rz-surface-2)] rz-hairline rounded-sm px-2 py-1.5 text-sm outline-none focus:border-[var(--rz-accent)]"
            />
          </label>

          {error && (
            <div className="text-[12px] text-red-400 font-mono">{error}</div>
          )}

          <div className="flex justify-end">
            <Button type="submit" disabled={submitting}>
              {submitting
                ? "Saving…"
                : credentials.length === 0
                  ? "Save key"
                  : "Rotate key"}
            </Button>
          </div>
        </form>
      </CardBody>
    </Card>
  );
}

/* ---- budget panel -------------------------------------------------- */

function BudgetPanel({
  state,
  headers,
  onChanged,
}: {
  state: Leaf<AIBudget>;
  headers: Record<string, string>;
  onChanged: () => void;
}) {
  const [input, setInput] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (state.kind === "ok") setInput(state.value.daily_usd);
  }, [state]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await setAIBudget(input, { headers });
      onChanged();
    } catch (e) {
      setError(
        e instanceof ApiError
          ? `${e.code ?? "error"}: ${e.message}`
          : e instanceof Error
            ? e.message
            : String(e),
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Daily AI budget</CardTitle>
      </CardHeader>
      <CardBody>
        {state.kind === "loading" && (
          <p className="text-sm text-[var(--rz-fg-muted)]">Loading…</p>
        )}
        {state.kind === "error" && (
          <p className="text-sm text-red-400">{state.message}</p>
        )}
        {state.kind === "ok" && (
          <div className="flex flex-col gap-4">
            <div className="grid grid-cols-3 gap-4 text-[12px] font-mono">
              <div>
                <div className="text-[var(--rz-fg-subtle)]">current</div>
                <div className="mt-1 text-lg">
                  ${state.value.daily_usd}
                </div>
              </div>
              <div>
                <div className="text-[var(--rz-fg-subtle)]">used · 24h</div>
                <div className="mt-1 text-lg">
                  ${state.value.used_usd_24h}
                </div>
              </div>
              <div>
                <div className="text-[var(--rz-fg-subtle)]">platform max</div>
                <div className="mt-1 text-lg">
                  ${state.value.max_daily_usd}
                </div>
              </div>
            </div>

            <form onSubmit={submit} className="flex gap-2 items-end">
              <label className="flex flex-col gap-1 text-[12px] flex-1">
                <span className="text-[var(--rz-fg-muted)]">
                  Set new daily limit (USD)
                </span>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  max={state.value.max_daily_usd}
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  className="bg-[var(--rz-surface-2)] rz-hairline rounded-sm px-2 py-1.5 text-sm font-mono outline-none focus:border-[var(--rz-accent)]"
                />
              </label>
              <Button type="submit" disabled={submitting}>
                {submitting ? "Saving…" : "Update"}
              </Button>
            </form>

            {error && (
              <div className="text-[12px] text-red-400 font-mono">{error}</div>
            )}

            <p className="text-[11px] text-[var(--rz-fg-subtle)]">
              Values above the platform max are silently clamped (see{" "}
              <span className="font-mono">app/ai/budget.py::_clamp_budget</span>
              ). AI calls return 429 once the rolling-24h spend meets or
              exceeds this budget.
            </p>
          </div>
        )}
      </CardBody>
    </Card>
  );
}
