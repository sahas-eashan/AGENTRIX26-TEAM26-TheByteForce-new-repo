from decimal import Decimal

from tourist_companion_ai.schemas import PlanningRequest
from tourist_companion_ai.tools.travel_rag_engine import (
    build_culture_rag_documents,
    build_planning_rag_documents,
    destination_rag_scores,
    html_to_travel_text,
    retrieve_culture_rag,
    retrieve_destination_rag,
    retrieve_travel_rag,
    scrape_travel_knowledge,
)


def _planning_data():
    return {
        "destinations": [
            {
                "name": "Ella",
                "region": "Uva",
                "interests": ["tea estates", "scenic trains", "hiking"],
                "recommended_nights": 2,
                "hotel_area": "Ella railway station side",
                "meal_suggestions": ["Local rotti", "Hill-country rice and curry"],
                "activity_options": [
                    {
                        "description": "Nine Arches Bridge and tea viewpoint",
                        "interests": ["scenic trains", "tea estates"],
                        "duration_hours": 3,
                        "cost_lkr": 2000,
                        "intensity": "low",
                    }
                ],
                "accommodation_lkr": {
                    "budget": 6500,
                    "balanced": 12000,
                    "comfortable": 20000,
                },
            },
            {
                "name": "Mirissa",
                "region": "Southern",
                "interests": ["beaches", "wildlife"],
                "recommended_nights": 2,
                "hotel_area": "Mirissa beach road",
                "meal_suggestions": ["Seafood kotthu"],
                "activity_options": [
                    {
                        "description": "Responsible whale-watching operator check",
                        "interests": ["wildlife"],
                        "duration_hours": 4,
                        "cost_lkr": 9000,
                        "intensity": "medium",
                    }
                ],
                "accommodation_lkr": {
                    "budget": 5500,
                    "balanced": 10000,
                    "comfortable": 16500,
                },
            },
        ]
    }


def _culture_data():
    return {
        "culture_etiquette": [
            {
                "context": "temple",
                "location": "Sri Lanka",
                "risk_level": "medium",
                "rules": [
                    "Cover shoulders and knees.",
                    "Remove shoes and hats before entering shrine areas.",
                ],
            },
            {
                "context": "wildlife",
                "location": "Sri Lanka",
                "risk_level": "medium",
                "rules": ["Use licensed operators.", "Do not feed or approach animals."],
            },
        ]
    }


def test_html_to_travel_text_removes_navigation_and_scripts() -> None:
    html = """
    <html>
      <head>
        <title>Ella Travel Guide</title>
        <script>window.secret = "not content"</script>
      </head>
      <body>
        <nav>Book ads</nav>
        <h1>Ella</h1>
        <p>Scenic trains, tea estates, and easy viewpoints.</p>
        <footer>Footer links</footer>
      </body>
    </html>
    """

    title, text = html_to_travel_text(html)

    assert title == "Ella Travel Guide"
    assert "Scenic trains" in text
    assert "Book ads" not in text
    assert "window.secret" not in text


def test_destination_rag_retrieves_relevant_travel_evidence() -> None:
    request = PlanningRequest(
        starting_point="Colombo",
        trip_days=3,
        budget=Decimal("150000.00"),
        currency="LKR",
        interests=["tea estates", "scenic trains"],
        avoid_tiring_activities=True,
    )

    results = retrieve_destination_rag(request, _planning_data(), top_k=2)

    assert results
    assert results[0].metadata["destination_name"] == "Ella"
    assert {"tea", "train"} & set(results[0].matched_terms)


def test_destination_rag_scores_accumulate_by_destination() -> None:
    request = PlanningRequest(
        starting_point="Colombo",
        trip_days=2,
        budget=Decimal("100000.00"),
        currency="LKR",
        interests=["beaches", "wildlife"],
    )

    scores = destination_rag_scores(request, _planning_data())

    assert scores["Mirissa"] > scores.get("Ella", 0)


def test_culture_rag_retrieves_temple_rules() -> None:
    results = retrieve_culture_rag(
        "temple in Kandy what should I wear culture etiquette rules",
        _culture_data(),
        top_k=1,
    )

    assert results
    assert results[0].metadata["context"] == "temple"
    assert "Cover shoulders and knees." in results[0].metadata["rules"]


def test_scraped_html_can_be_indexed_and_retrieved(monkeypatch) -> None:
    html = """
    <html>
      <head><title>Kandy Temple Rules</title></head>
      <body>
        <h1>Temple visit guidance</h1>
        <p>Visitors should cover shoulders and knees and remove shoes.</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        return html, "https://travel.example/kandy-temple"

    monkeypatch.setattr(
        "tourist_companion_ai.tools.travel_rag_engine.fetch_permitted_html",
        fake_fetch,
    )

    scraped = scrape_travel_knowledge(
        "https://travel.example/kandy-temple",
        tags=["culture", "etiquette"],
    )
    results = retrieve_travel_rag("temple dress rules", [scraped.document], top_k=1)

    assert scraped.final_url == "https://travel.example/kandy-temple"
    assert scraped.chunks
    assert results[0].title == "Kandy Temple Rules"
