import { api } from "../messaging/api.js";
import { demoMode } from "../../auth.js";

// Demo mode stands in for the authenticator prompt. Real deployments use the security API.
export async function roleStepUp(entityId, entityType = "organization") {
  if (!demoMode) throw new Error("Confirm this change with your authenticator app.");
  const result = await api("/demo/step-up", "POST", {
    purpose: "role_change", entity_type: entityType, entity_id: entityId,
  });
  return result.id;
}