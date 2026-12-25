import { api } from "../messaging/api.js";
import { demoMode } from "../../auth.js";

// Demo mode stands in for the authenticator prompt. Real deployments use the security API.
export async function stepUp(purpose, entityType, entityId) {
  if (!demoMode) throw new Error("Confirm this change with your authenticator app.");
  const result = await api("/demo/step-up", "POST", {
    purpose, entity_type: entityType, entity_id: entityId,
  });
  return result.id;
}

export const roleStepUp = (entityId, entityType = "organization") => stepUp("role_change", entityType, entityId);
