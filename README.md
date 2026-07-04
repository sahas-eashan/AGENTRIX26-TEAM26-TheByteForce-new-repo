Yes. The best way is to build it **divide-and-conquer**, where every agent is created, tested, verified, and only then integrated under the final Supervisor/Orchestrator Agent.

For your case, use CrewAI in two layers: **Crews** for agent collaboration and **Flows** for controlling the full application state. CrewAI describes agents as autonomous units that can perform tasks, make decisions based on role/goal, use tools, collaborate with other agents, and maintain memory; tools provide callable external capabilities such as search, data analysis, and custom actions. ([CrewAI Documentation][1]) ([CrewAI Documentation][2]) CrewAI also supports sequential and hierarchical processes, where sequential is useful for fixed task order and hierarchical is useful when a manager agent delegates work to specialists. ([CrewAI Documentation][3]) For your system, this matches the tourism problem well because the domain needs planning, booking, monitoring, budgeting, weather/risk checks, and proactive recovery from disruptions.

## Development strategy

Do **not** build the full multi-agent system at once. Build it like this:

```text
Tools first → Individual agents → Agent test prompts → Pairwise integration → Final orchestrator → Full demo scenarios
```

The main rule should be:

> Each agent must work correctly alone before it is allowed to talk to another agent.

---

# Phase 0: Define common data contracts first

Before writing agents, define the common input/output structures. This prevents messy agent-to-agent communication later.

Use shared JSON-style objects such as:

```text
TouristProfile
- user_id
- nationality/local_or_foreign
- budget
- currency
- trip_days
- interests
- travel_style
- disliked_activities
- food_preferences
- mobility_constraints
- previous_feedback

ItineraryDraft
- day_number
- city/location
- activities
- transport
- hotel_area
- meal_suggestions
- estimated_cost
- time_feasibility_status
- risk_notes

RouteLeg
- origin
- destination
- distance_km
- estimated_travel_time
- transport_mode
- estimated_cost
- route_feasibility_status
- transfer_notes

TransportOption
- mode: public_transport / taxi / private_car / train / bus / mixed
- route_summary
- total_distance_km
- total_travel_time
- total_estimated_cost
- comfort_level
- recommended_for
- constraints_or_warnings

BudgetDecision
- total_budget
- already_spent
- remaining_budget
- proposed_cost
- status: within_budget / tight / over_budget
- trade_off_suggestions

RiskReport
- weather_status
- safety_status
- attraction_status
- cultural_notes
- risk_level
- recommended_action

ReplanProposal
- reason_for_replan
- original_plan_problem
- alternative_options
- cost_difference
- recommended_option
```

This is very important. When agents talk to each other, they should exchange structured objects, not only long natural-language paragraphs.

---

# Phase 0.5: Define agent communication first

Before integrating agents, define who talks to whom and which structured object is passed. Internal agents should communicate through typed contracts. The Communication Agent is only the user boundary: it rewrites internal outputs into clear messages, asks questions, translates, and requests confirmation.

## Communication rules

```text
User-facing communication:
User <-> Communication Agent <-> Supervisor Agent

Internal communication:
Supervisor Agent <-> Specialist Agents
Specialist Agent <-> Specialist Agent through typed request/response objects only
```

- Do not pass long free-text paragraphs between agents when a schema exists.
- Do not let the Communication Agent make planning, budget, booking, route, or risk decisions.
- Do not let specialist agents speak directly to the user; send final outputs to the Communication Agent.
- Every plan-changing output must include whether user confirmation is required.
- Every cost-changing output must be checked by the Budget Guardian Agent.
- Every route-changing output must be checked by the Distance & Cost Evaluation Agent.
- Every weather, safety, opening-hours, or suitability concern must be checked by the Live Context & Risk Agent.

## Agent-to-agent communication map

| From | To | Data passed | Purpose |
|---|---|---|---|
| Communication Agent | Supervisor Agent | `CommunicationRequest`, normalized user intent | Convert user message into a routing-ready request. |
| Supervisor Agent | Planning & Personalization Agent | `PlanningRequest`, `TouristProfile` | Create or revise the draft itinerary. |
| Planning & Personalization Agent | Distance & Cost Evaluation Agent | `DistanceCostRequest`, route legs | Validate geographic order, travel time, transport mode, and route cost. |
| Distance & Cost Evaluation Agent | Planning & Personalization Agent | `DistanceCostResponse`, route warnings | Return feasible route choices or reject unrealistic travel days. |
| Planning & Personalization Agent | Budget Guardian Agent | `BudgetScenario` | Check whether the proposed itinerary fits the budget. |
| Budget Guardian Agent | Planning & Personalization Agent | `BudgetDecision` | Approve, flag tight budget, or require trade-offs. |
| Planning & Personalization Agent | Live Context & Risk Agent | `LiveContextRiskRequest` | Check weather, safety, attraction, and cultural risks before presenting a draft. |
| Live Context & Risk Agent | Planning/Replanning Agent | `RiskReport`, `RiskDecision` | Say whether the plan can continue, should be modified, or should be replaced. |
| Planning & Personalization Agent | Booking & Commerce Agent | `ItineraryDraft`, destination, dates, budget limits | Search proposal-only hotel, restaurant, or commerce options. |
| Booking & Commerce Agent | Budget Guardian Agent | `BookingProposal`, proposed costs | Validate affordability before user confirmation. |
| Monitoring & Replanning Agent | Live Context & Risk Agent | activity, location, date, external change | Verify live risks before replanning. |
| Monitoring & Replanning Agent | Distance & Cost Evaluation Agent | updated route or replacement location | Validate transport feasibility for the changed itinerary. |
| Monitoring & Replanning Agent | Budget Guardian Agent | `BudgetStatusSnapshot`, proposed alternative costs | Check whether replanning keeps the remaining trip affordable. |
| Monitoring & Replanning Agent | Communication Agent | `MonitoringReplanResponse`, `NotificationMessage` | Alert the user and ask for confirmation. |
| Any specialist agent | Communication Agent | final structured response | Present results clearly without changing the decision. |

## Main communication patterns

### Initial planning

```text
User
  ->
Communication Agent parses request
  ->
Supervisor Agent routes task
  ->
Planning Agent drafts itinerary
  ->
Distance & Cost Agent validates travel legs
  ->
Budget Guardian Agent validates full cost
  ->
Live Context & Risk Agent checks obvious risks
  ->
Communication Agent presents draft and asks for confirmation
```

### Booking or upgrade

```text
User asks for hotel, food, or transport option
  ->
Communication Agent normalizes request
  ->
Supervisor Agent routes to Booking & Commerce Agent
  ->
Booking & Commerce Agent creates proposal
  ->
Budget Guardian Agent validates cost impact
  ->
Communication Agent explains trade-off and asks for confirmation
```

### Proactive replanning

```text
Monitoring & Replanning Agent detects issue
  ->
Live Context & Risk Agent verifies risk if needed
  ->
Planning/Replanning creates alternatives
  ->
Distance & Cost Agent validates route impact
  ->
Budget Guardian Agent validates cost impact
  ->
Communication Agent alerts user and asks for confirmation
```

### Feedback learning

```text
Communication Agent asks short feedback questions
  ->
Monitoring & Replanning Agent records feedback signal
  ->
Preference Memory Tool updates profile context
  ->
Planning Agent uses updated preferences in future plans
```

---

# Phase 1: Build and test tools first

Before building agents, create mock or real versions of the tools.

Start with simple mock tools:

```text
Profile DB Tool
Destination RAG Tool
Python Budget Calculator Tool
Hotel Search / Booking Tool
Weather Tool
Map Distance Tool
Route Optimization Tool
Public Transport Cost Tool
Taxi/Fare Estimate Tool
Restaurant Search Tool
Transport Search Tool
Feedback Tool
Notification Tool
```

At the beginning, these tools can return hardcoded sample data. Later, you can replace them with real APIs, vector databases, or the WSO2 hotel booking sample.

For CrewAI, tools are the right place for fixed actions such as calculator execution, API calls, database reads, RAG retrieval, and search. The agent should decide **when to use the tool**, but the tool should perform the actual action. ([CrewAI Documentation][2])

---

# Phase 2: Build Agent 1 — Budget Guardian Agent

Build this first because it will be used by almost every other agent.

## Purpose

The Budget Guardian Agent checks whether plans, hotels, transport, food, and activities fit the tourist’s budget. It also suggests trade-offs when the user wants a better option.

## Tools

```text
Python Calculator Tool
Budget Ledger DB Tool
Currency Conversion Tool
Cost Estimation Tool
Scenario Simulation Tool
```

## Test prompts

Use prompts like:

```text
I have LKR 150,000 for 5 days. Hotel costs 60,000, transport 40,000, food 25,000, and activities 20,000. Am I within budget?
```

```text
I want to upgrade my hotel. It costs LKR 18,000 extra. My remaining budget is LKR 45,000 for 3 days. What should I reduce?
```

```text
I already spent LKR 90,000 from a LKR 160,000 budget and I have 4 days left. Give me a safe daily budget with LKR 20,000 emergency reserve.
```

## Pass criteria

The agent should calculate correctly, explain whether the plan is safe or risky, and suggest practical trade-offs. It should not simply say “over budget.” It must say what to reduce.

---

# Phase 3: Build Agent 2 — Planning & Personalization Agent

After the Budget Agent works, build the Planning Agent.

## Purpose

The Planning Agent creates the initial itinerary based on user preferences, available days, starting point, travel style, budget, and interests.

It should propose destination order and daily activities, then call the Distance & Cost Evaluation Agent to validate route distance, transport mode, travel time, and transport cost.

## Tools

```text
Profile DB Tool
Preference Memory Tool
Destination RAG Tool
Distance & Cost Evaluation Agent
Itinerary Feasibility Tool
Time Scheduling Tool
```

## Test prompts

```text
Plan a 5-day Sri Lanka trip starting from Colombo. I like beaches, wildlife, and local food. My budget is LKR 150,000.
```

```text
Plan a 3-day low-budget trip for a local tourist from Colombo. Avoid expensive hotels and include public transport.
```

```text
Plan a 7-day trip for a foreign tourist who likes culture, tea estates, scenic trains, and beaches. Avoid very tiring activities.
```

## Pass criteria

The plan must be geographically realistic, time-feasible, and personalized. It should not create impossible routes like Colombo → Sigiriya → Ella → Mirissa in one day. It must produce a draft itinerary, not final confirmation.

At this stage, the Planning Agent should call the Distance & Cost Evaluation Agent first, then call the Budget Agent manually or through a test wrapper to check whether the proposed itinerary is financially possible.

---

# Phase 4: Build Agent 3 — Distance & Cost Evaluation Agent

Build this after the Planning Agent because every itinerary needs realistic routing, travel time, and transport cost validation.

## Purpose

The Distance & Cost Evaluation Agent measures travel distance, finds the shortest realistic route between destinations, estimates public transport and taxi costs, and recommends the best transport option according to the user’s budget, time, comfort, luggage, accessibility, and travel-style requirements.

It should support two different questions:

1. “What is the nearest or shortest destination or route?”
2. “What transport mode fits this user best: public transport, taxi/private car, train, bus, or mixed route?”

## Tools

```text
Geocoding / Location Lookup Tool
Map Distance Tool
Route Optimization Tool
Public Transport Timetable Tool
Public Transport Cost Tool
Taxi/Fare Estimate Tool
Walking/Local Transfer Tool
Transport Constraint Tool
```

For MVP, these can use mock Sri Lanka route data. Later, replace them with map APIs, local bus/train schedule data, taxi fare APIs, or provider integrations.

## Test prompts

```text
Find the shortest realistic route from Colombo to Ella for a budget traveller using public transport.
```

```text
I am in Galle Fort. Suggest the nearest beach destination and compare tuk-tuk, taxi, and public transport costs.
```

```text
For a family tourist going from Kandy to Nuwara Eliya, compare taxi and public transport by time, cost, and comfort.
```

```text
Plan the transport legs for Colombo → Sigiriya → Kandy without making the day too tiring.
```

## Pass criteria

The agent must return route distance, estimated travel time, transport mode, estimated cost, and a clear recommendation. It must not choose the cheapest route blindly if it violates the user’s comfort, safety, accessibility, luggage, or time constraints.

It should flag unrealistic routes, for example when a day has too many transfers or when public transport would consume most of the day. It should give alternatives such as:

```text
Cheapest: public bus/train
Fastest: taxi/private car
Balanced: train + short taxi transfer
```

Important rule:

> Planning Agent proposes destinations. Distance & Cost Agent validates routes and transport costs. Budget Agent validates the full financial plan.

---

# Phase 5: Build Agent 4 — Booking & Commerce Agent

Build this after the Planning, Distance & Cost, and Budget agents because booking decisions depend on itinerary, transport feasibility, and budget.

## Purpose

This agent handles hotel, food, transport provider, and booking-related decisions.

## Tools

```text
Hotel Booking Tool
Hotel Availability Tool
Hotel Policy Tool
Restaurant Search Tool
Transport Provider Tool
Booking Confirmation Tool
```

The WSO2 hotel booking sample can be adapted here as the hotel-booking module, while CrewAI handles wider multi-agent coordination around it.

## Test prompts

```text
Find a hotel in Ella under LKR 12,000 per night for two people.
```

```text
I want a better hotel in Kandy, but my budget is limited. Check whether this is possible.
```

```text
Suggest affordable dinner options near Galle Fort for a tourist who wants local food.
```

## Pass criteria

The Booking Agent should not finalize anything without budget validation and user confirmation. For MVP, it can return “booking proposal” instead of actually booking.

Important rule:

> Booking Agent proposes. Budget Agent validates. User confirms. Only then booking happens.

---

# Phase 6: Build Agent 5 — Live Context & Risk Agent

This agent handles the dynamic real-world information.

## Purpose

It checks weather, safety, transport disruptions, opening hours, cultural rules, and attraction suitability.

## Tools

```text
Weather Tool
Safety Advisory Tool
Attraction Status Tool
Transport Disruption Tool
Event/Festival Tool
Culture/Etiquette RAG Tool
```

## Test prompts

```text
Is it safe to do a hike in Ella tomorrow if heavy rain is expected?
```

```text
I am visiting a temple in Kandy today. What should I wear and what rules should I follow?
```

```text
My plan includes whale watching tomorrow. Check whether weather risk should affect the plan.
```

## Pass criteria

The agent should identify risk clearly and recommend actions. It should not just provide generic warnings. It must say whether the plan can continue, should be modified, or should be replaced.

---

# Phase 7: Build Agent 6 — Monitoring & Replanning Agent

This is the proactive part.

## Purpose

It monitors trip progress, user feedback, budget status, and external changes, then triggers replanning.

## Tools

```text
Trip Progress Tool
Feedback Tool
Budget Status Tool
Replanning Tool
Notification Tool
Itinerary Update Tool
```

## Test prompts

```text
The user planned to visit Little Adam's Peak tomorrow, but heavy rain is expected. Replan the day.
```

```text
The user rated Sigiriya as bad because it was too crowded. Adjust the next two days.
```

```text
The user spent LKR 20,000 more than expected today. Replan the remaining trip to stay within budget.
```

## Pass criteria

The agent must explain why replanning is needed, generate alternatives, consult the Budget Agent, and produce an updated plan.

This is where you prove “proactive AI.”

---

# Phase 8: Build Agent 7 — Communication Agent

Build this near the end because it depends on what the other agents return.

## Purpose

This agent converts internal agent outputs into user-friendly messages. It also handles short questions, feedback collection, translation, and alerts.

## Tools

```text
Chat Tool
Voice Tool
Translation Tool
Quick Question Tool
Alert Message Tool
Feedback Form Tool
```

## Test prompts

```text
Convert this internal replan result into a simple message for a foreign tourist.
```

```text
Ask the user for feedback after an activity using only 2 short questions.
```

```text
Explain a budget trade-off in a polite and simple way.
```

## Pass criteria

The Communication Agent should not make planning decisions. It should only present decisions clearly and ask the user for confirmation when needed.

---

# Phase 9: Pairwise integration testing

After each agent works alone, test them in pairs.

## Planning Agent + Budget Guardian Agent

Test:

```text
Create a 5-day plan under LKR 150,000 and let the Budget Agent validate it.
```

Expected:

Planning creates draft → Distance & Cost Agent validates transport legs → Budget checks → Planning revises if over budget.

## Planning Agent + Distance & Cost Evaluation Agent

Test:

```text
Create a 5-day route from Colombo with beaches and wildlife, then choose the shortest feasible transport legs with public transport and taxi alternatives.
```

Expected:

Planning proposes destinations → Distance & Cost Agent orders nearby locations, calculates route time/cost, and rejects unrealistic transfer days.

## Distance & Cost Evaluation Agent + Budget Guardian Agent

Test:

```text
Compare public transport and taxi for Colombo to Galle to Mirissa under a low budget.
```

Expected:

Distance & Cost Agent returns transport options → Budget Agent validates affordability → user receives cheapest, fastest, and balanced choices.

## Booking Agent + Budget Guardian Agent

Test:

```text
User wants to upgrade hotel by LKR 18,000. Check if possible and suggest trade-offs.
```

Expected:

Booking finds upgrade → Budget simulates options → user gets trade-off choices.

## Risk Agent + Replanning Agent

Test:

```text
Rain affects tomorrow’s hike. Generate a new plan.
```

Expected:

Risk detects problem → Replanning creates alternatives.

## Replanning Agent + Budget Agent

Test:

```text
Replan tomorrow with 3 alternatives and choose the one that fits remaining budget.
```

Expected:

Each alternative has cost impact and budget status.

This pairwise testing prevents final integration from becoming confusing.

---

# Phase 10: Final Orchestrator Agent

Only after the agents are tested separately, build the Main Supervisor Agent.

## Purpose

The Supervisor Agent receives the user request and decides which agent or agents should handle it.

In CrewAI, use:

```text
Hierarchical process → for final orchestrator
Sequential process → for predictable workflows
CrewAI Flow → for stateful trip lifecycle
```

CrewAI’s documentation says hierarchical execution uses a manager agent to coordinate, delegate, and validate outcomes; Flows can manage state, control execution, persist progress, and support long-running workflows. ([CrewAI Documentation][3]) ([CrewAI Documentation][4])

## Implemented supervisor runtime

The project uses a real CrewAI Flow for supervisor-level orchestration:

```text
src/tourist_companion_ai/agents/supervisor_agent.py
- SupervisorOrchestratorFlow
- SupervisorFlowState
- SupervisorFlowMode
- create_supervisor_orchestrator_flow()
- kickoff_initial_planning_flow()
- kickoff_booking_budget_flow()
- kickoff_proactive_replanning_flow()
- kickoff_feedback_learning_flow()
```

The Flow uses a CrewAI router to select exactly one workflow:

```text
initial_planning
booking_budget
proactive_replanning
feedback_learning
```

There are no silent fallback branches. If required typed state is missing, the Flow raises an error instead of guessing.

## Natural-language supervisor CLI

Use `run --prompt` to route a natural-language request through one complete
supervisor workflow. Automatic routing supports `initial_planning`,
`booking_budget`, `proactive_replanning`, and `feedback_learning`.

```powershell
python -m tourist_companion_ai.cli run --prompt "Plan a 6-day wildlife and beach trip starting from Colombo with an LKR 180,000 budget"
```

Planning prompts must state the trip length, starting point, interests, and an
explicit LKR budget. Hotel searches additionally require dates and the total
trip budget used by the Budget Guardian:

```powershell
python -m tourist_companion_ai.cli run `
  --prompt "Find a hotel in Ella under LKR 12,000 for 2 people" `
  --check-in 2026-08-10 `
  --check-out 2026-08-12 `
  --total-budget 150000 `
  --emergency-reserve 10000
```

Use `--workflow` to choose a workflow explicitly and `--json` to print the
complete typed result, including every agent handoff.

For a persistent terminal interface while the graphical UI is being built,
start interactive chat mode:

```powershell
python -m tourist_companion_ai.cli chat
```

Every message at `You>` is handled by a CrewAI/Gemini communication agent,
including greetings, questions, workflow routing, and `yes` or `no`
confirmation replies. Recent turns are passed back to the communication agent
as session memory, so short clarification answers are resolved against the
previous question. Direct origin-to-destination questions are routed to the
Distance & Cost Agent. Use `/quit` to exit. Confirmation applies only to the
current console session; it never creates an external booking, payment, or
persistent plan mutation.

The terminal displays the complete day-by-day itinerary after an initial
planning workflow. The latest structured result remains available to the LLM
for follow-up questions while that console process is open. Saying `yes`
records acceptance only in memory for that process; it does not mark a trip as
active or save it to Supabase. Persistent trip activation is deferred to the
future UI/application service.

Planning prompts may state a budget in LKR or another explicit currency such
as USD. Non-LKR amounts are converted approximately into LKR using the live
ExchangeRate-API endpoint. The structured request preserves the original
amount, conversion rate, provider URL, and provider update timestamp. If the
live provider is unavailable, planning fails explicitly instead of using a
cached or invented rate. Transient network, HTTP 429, and provider 5xx failures
are retried briefly against the same provider before the request fails.

## Python HTTP API for the frontend

The frontend connects to the Python agents through a FastAPI boundary:

```powershell
tourist-companion-api
```

The API exposes the same paths expected by `frontEnd/src/services/ai-adapter.ts`:

```text
POST /api/ai/trip-plan
POST /api/ai/risk-check
GET  /health
```

Set the frontend server environment explicitly:

```powershell
$env:AI_BACKEND_URL="http://127.0.0.1:8000"
npm --prefix frontEnd run dev
```

There is no product fallback from the frontend to mock plans. If
`AI_BACKEND_URL` is missing or the Python API fails, the request fails so the
integration problem is visible during demos and tests.

## Final orchestration flow

```text
User
  ↓
Communication Agent
  ↓
Main Supervisor Agent
  ↓
Planning & Personalization Agent
  ↓
Distance & Cost Evaluation Agent
  ↓
Budget Guardian Agent
  ↓
Live Context & Risk Agent
  ↓
Booking & Commerce Agent
  ↓
Budget Guardian Agent final validation
  ↓
Communication Agent
  ↓
User
```

For proactive situations:

```text
Monitoring & Replanning Agent detects issue
  ↓
Live Context & Risk Agent verifies issue
  ↓
Planning Agent generates alternatives
  ↓
Distance & Cost Agent validates route and transport costs
  ↓
Budget Guardian Agent validates alternatives
  ↓
Supervisor Agent selects best option
  ↓
Communication Agent alerts user
```

---

# Phase 11: Full demo scenarios

For the final project/demo, prepare 4 strong scenarios.

## Scenario 1: Initial trip planning

User:

```text
I am a foreign tourist. I have 6 days in Sri Lanka. I like wildlife, beaches, scenic trains, and local food. My budget is 600 USD.
```

Expected system behavior:

Planning Agent creates itinerary, Distance & Cost Agent validates the route and transport choices, Budget Agent validates, Risk Agent checks obvious risks, Booking Agent suggests hotel areas, Communication Agent presents final plan.

## Scenario 2: Hotel upgrade trade-off

User:

```text
I want a better hotel in Ella. It costs LKR 18,000 more. Can I still stay within budget?
```

Expected system behavior:

Booking Agent checks hotel, Distance & Cost Agent offers cheaper transport alternatives if needed, Budget Agent simulates trade-offs, Planning Agent adjusts transport or activities, Communication Agent asks for confirmation.

## Scenario 3: Weather-triggered proactive replanning

System trigger:

```text
Heavy rain expected tomorrow in Ella. Planned activity is a hike.
```

Expected system behavior:

Risk Agent flags the hike, Replanning Agent suggests alternatives, Distance & Cost Agent validates route impact, Budget Agent validates costs, Communication Agent alerts user.

## Scenario 4: Feedback-based personalization

User feedback:

```text
Sigiriya was bad. Too crowded.
```

Expected system behavior:

Monitoring Agent records feedback, Preference Memory Tool updates user profile, Planning Agent avoids crowded times or suggests quieter alternatives.

---

# Recommended CrewAI project structure

```text
tourist_companion_ai/
│
├── agents/
│   ├── planning_agent.py
│   ├── distance_cost_agent.py
│   ├── budget_guardian_agent.py
│   ├── booking_commerce_agent.py
│   ├── live_context_risk_agent.py
│   ├── monitoring_replanning_agent.py
│   ├── communication_agent.py
│   └── supervisor_agent.py
│
├── tools/
│   ├── profile_db_tool.py
│   ├── destination_rag_tool.py
│   ├── budget_calculator_tool.py
│   ├── hotel_booking_tool.py
│   ├── weather_tool.py
│   ├── maps_tool.py
│   ├── route_optimizer_tool.py
│   ├── public_transport_cost_tool.py
│   ├── taxi_fare_estimator_tool.py
│   ├── restaurant_search_tool.py
│   ├── transport_search_tool.py
│   └── notification_tool.py
│
├── tasks/
│   ├── planning_tasks.py
│   ├── distance_cost_tasks.py
│   ├── budget_tasks.py
│   ├── booking_tasks.py
│   ├── risk_tasks.py
│   ├── replanning_tasks.py
│   └── supervisor_tasks.py
│
├── flows/
│   ├── initial_planning_flow.py
│   ├── booking_flow.py
│   ├── proactive_replanning_flow.py
│   └── feedback_learning_flow.py
│
├── tests/
│   ├── test_budget_agent.py
│   ├── test_planning_agent.py
│   ├── test_distance_cost_agent.py
│   ├── test_booking_agent.py
│   ├── test_risk_agent.py
│   ├── test_replanning_agent.py
│   └── test_supervisor_integration.py
│
└── data/
    ├── sample_profiles.json
    ├── sample_destinations.json
    ├── sample_hotels.json
    └── sample_weather.json
```

---

# Verification method

For every agent, keep a small test log:

```text
Agent name:
Test prompt:
Tools called:
Output:
Expected behavior:
Pass/fail:
Issue found:
Fix applied:
```

CrewAI tracing/observability is useful here because tracing helps monitor and debug crew and flow execution in real time. ([CrewAI Documentation][5]) Use this especially during final integration, because multi-agent systems can fail silently if one agent gives a weak output and the next agent trusts it.

---

# Final development order

Use this exact order:

```text
1. Define shared schemas and mock data
2. Build tools
3. Build Budget Guardian Agent
4. Build Planning & Personalization Agent
5. Build Distance & Cost Evaluation Agent
6. Integrate Planning + Distance/Cost
7. Integrate Planning + Distance/Cost + Budget
8. Build Booking & Commerce Agent
9. Integrate Booking + Budget
10. Build Live Context & Risk Agent
11. Build Monitoring & Replanning Agent
12. Integrate Risk + Replanning + Distance/Cost + Budget
13. Build Communication Agent
14. Build Main Supervisor Agent
15. Run full end-to-end demo scenarios
16. Replace mock tools with real APIs/RAG/maps/transport/hotel booking modules
17. Add tracing, logs, and final evaluation
```

The most important thing is to avoid building the Supervisor first. The Supervisor should come last, after the specialist agents are reliable.

Your final project claim can be:

> “The system was developed using a divide-and-conquer strategy. Each specialist agent was first implemented and validated independently using targeted tourism prompts. After individual verification, agents were integrated pairwise to test collaboration patterns such as planning-route validation, distance/cost-budget validation, booking-budget negotiation, and risk-triggered replanning. Finally, a CrewAI-based Supervisor Agent was introduced to orchestrate the complete tourist companion workflow using hierarchical delegation and stateful flows.”

[1]: https://docs.crewai.com/en/concepts/agents?utm_source=chatgpt.com "Agents"
[2]: https://docs.crewai.com/en/concepts/tools?utm_source=chatgpt.com "Tools"
[3]: https://docs.crewai.com/en/concepts/crews?utm_source=chatgpt.com "Crews"
[4]: https://docs.crewai.com/en/introduction?utm_source=chatgpt.com "Introduction"
[5]: https://docs.crewai.com/en/observability/tracing?utm_source=chatgpt.com "CrewAI Tracing"
