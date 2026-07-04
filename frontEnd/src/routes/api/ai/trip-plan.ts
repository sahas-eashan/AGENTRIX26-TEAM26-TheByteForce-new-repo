import { createFileRoute } from "@tanstack/react-router";
import { generateTripPlan } from "@/services/ai-adapter";
import { plannerRequestSchema } from "@/functions/tourism-validation";

export const Route = createFileRoute("/api/ai/trip-plan")({
  server: {
    handlers: {
      POST: async ({ request }) => {
        try {
          const body = await request.json();
          const input = plannerRequestSchema.parse(body);
          return Response.json(await generateTripPlan(input));
        } catch (error) {
          return Response.json(
            {
              error:
                error instanceof Error
                  ? error.message
                  : "Invalid trip-plan request",
            },
            { status: 400 },
          );
        }
      },
    },
  },
});
