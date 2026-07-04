import type {
  PlannerChatRequest,
  PlannerChatResponse,
  PlannerRequest,
  PlannerResponse,
  ProactiveReplanRequest,
  ProactiveReplanResponse,
  RiskCheckRequest,
  RiskCheckResponse,
} from "@/domain/tourism";

const timeoutMs = 180000;

function requireBackendUrl(): string {
  const backendUrl = process.env.AI_BACKEND_URL?.trim();
  if (!backendUrl) {
    throw new Error(
      "AI_BACKEND_URL is required. Start the Python agent API and set AI_BACKEND_URL to its base URL.",
    );
  }
  return backendUrl.replace(/\/$/, "");
}

async function postJson<TResponse>(
  url: string,
  body: unknown,
): Promise<TResponse> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    if (!response.ok) {
      const payload = (await response.json().catch(() => undefined)) as
        | { detail?: string; error?: string }
        | undefined;
      throw new Error(
        payload?.detail ??
          payload?.error ??
          `AI backend returned ${response.status}`,
      );
    }
    return (await response.json()) as TResponse;
  } finally {
    clearTimeout(timer);
  }
}

export async function generateTripPlan(
  request: PlannerRequest,
): Promise<PlannerResponse> {
  return postJson<PlannerResponse>(
    `${requireBackendUrl()}/api/ai/trip-plan`,
    request,
  );
}

export async function sendPlannerChat(
  request: PlannerChatRequest,
): Promise<PlannerChatResponse> {
  // Planner chat is intentionally backend-only: the UI does not parse travel
  // facts or fabricate draft plans when the AI service is unavailable.
  return postJson<PlannerChatResponse>(
    `${requireBackendUrl()}/api/ai/planner-chat`,
    request,
  );
}

export async function checkTripRisk(
  request: RiskCheckRequest,
): Promise<RiskCheckResponse> {
  return postJson<RiskCheckResponse>(
    `${requireBackendUrl()}/api/ai/risk-check`,
    request,
  );
}

export async function requestProactiveReplan(
  request: ProactiveReplanRequest,
): Promise<ProactiveReplanResponse> {
  return postJson<ProactiveReplanResponse>(
    `${requireBackendUrl()}/api/ai/proactive-replan`,
    request,
  );
}

export async function sendFeedbackLearning(
  request: ProactiveReplanRequest,
): Promise<ProactiveReplanResponse> {
  return postJson<ProactiveReplanResponse>(
    `${requireBackendUrl()}/api/ai/feedback-learning`,
    request,
  );
}
