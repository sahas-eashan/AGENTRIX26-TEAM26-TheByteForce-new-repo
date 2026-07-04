import { createFileRoute } from "@tanstack/react-router";
import { checkTripRisk } from "@/services/ai-adapter";
import { riskCheckSchema } from "@/functions/tourism-validation";

export const Route = createFileRoute("/api/ai/risk-check")({
  server: {
    handlers: {
      POST: async ({ request }) => {
        try {
          const body = await request.json();
          const input = riskCheckSchema.parse(body);
          return Response.json(await checkTripRisk(input));
        } catch (error) {
          return Response.json(
            {
              error:
                error instanceof Error
                  ? error.message
                  : "Invalid risk-check request",
            },
            { status: 400 },
          );
        }
      },
    },
  },
});
