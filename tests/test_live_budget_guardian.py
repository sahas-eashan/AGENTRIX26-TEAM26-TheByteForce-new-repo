import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

from tourist_companion_ai.agents.budget_guardian import run_budget_guardian
from tourist_companion_ai.schemas import BudgetScenario, BudgetStatus

load_dotenv()


@pytest.mark.live
@pytest.mark.skipif(not os.getenv("GEMINI_API_KEY"), reason="GEMINI_API_KEY is not configured")
def test_live_budget_guardian_returns_authoritative_decision() -> None:
    path = Path(__file__).parents[1] / "examples" / "budget_scenario.json"
    response = run_budget_guardian(BudgetScenario.model_validate_json(path.read_text()))
    assert response.decision.status == BudgetStatus.OVER_BUDGET
    assert response.decision.remaining_budget == 5000

