/**
 * Dev-auth hook. In local dev, we tag every API call with the
 * X-Dev-Tenant header. Production will replace this with the OIDC
 * session cookie path per ADR-0013.
 *
 * Reading from NEXT_PUBLIC_DEV_TENANT_ID at module load is fine
 * because it's not sensitive — it's a tenant identifier the backend
 * has already accepted as the default dev tenant.
 */

import { devTenantHeaders } from "./api";

const DEV_TENANT_ID =
  process.env.NEXT_PUBLIC_DEV_TENANT_ID ??
  "00000000-0000-0000-0000-000000000001";

export function useTenantHeaders(): Record<string, string> {
  return devTenantHeaders(DEV_TENANT_ID);
}
