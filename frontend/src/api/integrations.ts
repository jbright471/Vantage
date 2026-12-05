// Outbound integration health.

import { apiFetch as fetch } from "./http";
import type { IntegrationHealthRecord } from "./types";

export async function fetchIntegrationHealth(): Promise<IntegrationHealthRecord> {
  const response = await fetch("/api/integrations/health", {
    headers: {
      Accept: "application/json",
    },
  });

  if (!response.ok) {
    throw new Error(
      `Integration health request failed with status ${response.status}`,
    );
  }

  return (await response.json()) as IntegrationHealthRecord;
}
