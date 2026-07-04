# Combined Agents Check CLI

This folder contains a strict local CLI for checking how the combined agents communicate through the real CrewAI `SupervisorOrchestratorFlow`.

The CLI has no silent fallback behavior:

- `--runtime deterministic` uses deterministic engines explicitly for local checks.
- `--runtime crewai` calls the configured specialist agent functions and requires their environment config.
- `distance-live` uses Nominatim + OSRM live provider mode and requires `OSM_USER_AGENT` or `--user-agent`.

## Examples

```powershell
python check/combined_agents_cli.py --runtime deterministic planning `
  --start-date 2026-06-21 `
  --prompt "Plan a 3-day low-budget trip for a local tourist from Colombo. Starting from Colombo. I like culture, beaches, and local food. My budget is LKR 60,000. Avoid expensive hotels and include public transport."
```

```powershell
python check/combined_agents_cli.py --runtime deterministic replanning `
  --audience foreign `
  --prompt "The user planned to visit Little Adam's Peak tomorrow, but heavy rain is expected. Replan the day."
```

```powershell
python check/combined_agents_cli.py --runtime deterministic feedback `
  --prompt "The user rated Sigiriya as bad because it was too crowded. Adjust the next two days."
```

```powershell
python check/combined_agents_cli.py --runtime deterministic distance-live `
  --origin Colombo `
  --destination Ella `
  --mode taxi `
  --user-agent "tourist-companion-check/1.0"
```

```powershell
python check/combined_agents_cli.py --runtime deterministic hotel `
  --destination Ella `
  --check-in 2026-08-10 `
  --check-out 2026-08-12 `
  --budget 150000 `
  --spent 50000 `
  --reserve 10000 `
  --audience foreign
```

Add `--json` to print the full structured result.
