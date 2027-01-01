/**
 * Frontend config, read from env at build time.
 *
 * NEXT_PUBLIC_* names are the ones Next exposes to the browser;
 * anything without that prefix stays server-side.
 *
 * Fail-loud parity with backend/app/config.py: an unset or
 * obviously-wrong API URL crashes the module-load instead of the
 * first request, so a misconfigured deploy fails on build/boot, not
 * when a user clicks something.
 */

function required(name: string, value: string | undefined): string {
  if (!value || value.trim().length === 0) {
    throw new Error(
      `${name} is required. Set it in .env.local (dev) or in the deployment env ` +
        "(see frontend/.env.local.example).",
    );
  }
  return value.trim();
}

export const config = {
  /**
   * Backend API origin (protocol + host + optional port).
   * Examples:
   *   http://localhost:8000       (local dev against `uvicorn app.main:app --reload`)
   *   https://api.example.com     (prod, behind the reverse proxy)
   */
  apiUrl: required(
    "NEXT_PUBLIC_API_URL",
    process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000",
  ),
} as const;
