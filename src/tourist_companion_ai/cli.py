"""Command-line entry points for manually exercising specialist agents."""

from __future__ import annotations

import argparse
import getpass
import json
import logging
import os
import re
import sys
import warnings
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Sequence

from dotenv import load_dotenv
from pydantic import ValidationError

from tourist_companion_ai.commerce_schemas import (
    CommerceRequest,
    CommerceResponse,
    HotelSearchRequest,
    parse_commerce_request_json,
)
from tourist_companion_ai.schemas import (
    BudgetGuardianResponse,
    BudgetScenario,
    TouristProfile,
    UserFeedbackSignal,
)


def _add_natural_workflow_arguments(
    command: argparse.ArgumentParser,
    *,
    prompt_required: bool,
) -> None:
    """Add shared natural-language workflow options to a CLI command."""
    if prompt_required:
        command.add_argument("--prompt", required=True, help="natural-language travel request")
    command.add_argument(
        "--workflow",
        choices=(
            "auto",
            "initial_planning",
            "booking_budget",
            "proactive_replanning",
            "feedback_learning",
        ),
        default="auto",
        help="override automatic workflow detection",
    )
    command.add_argument("--start-date", type=date.fromisoformat)
    command.add_argument("--check-in", type=date.fromisoformat)
    command.add_argument("--check-out", type=date.fromisoformat)
    command.add_argument("--total-budget", type=Decimal)
    command.add_argument("--already-spent", type=Decimal, default=Decimal("0"))
    command.add_argument("--emergency-reserve", type=Decimal, default=Decimal("0"))
    command.add_argument("--json", action="store_true", help="print complete workflow results")


def _parser() -> argparse.ArgumentParser:
    """Build the command-line parser for specialist-agent commands."""
    parser = argparse.ArgumentParser(prog="tourist-companion")
    commands = parser.add_subparsers(dest="command", required=True)

    budget = commands.add_parser("budget", help="run the Budget Guardian")
    budget.add_argument("--input", type=Path, required=True, help="scenario JSON file")
    budget.add_argument("--json", action="store_true", help="print structured JSON")

    commerce = commands.add_parser("commerce", help="run the Booking & Commerce Agent")
    commerce.add_argument("--input", type=Path, required=True, help="commerce request JSON")
    commerce.add_argument("--json", action="store_true", help="print structured JSON")

    auth = commands.add_parser("auth", help="sign up, sign in, or sign out with Supabase")
    auth_commands = auth.add_subparsers(dest="auth_command", required=True)
    signup = auth_commands.add_parser("signup", help="create a new account")
    signup.add_argument("--email", required=True)
    signup.add_argument("--password")
    login = auth_commands.add_parser("login", help="sign in to an existing account")
    login.add_argument("--email", required=True)
    login.add_argument("--password")
    auth_commands.add_parser("logout", help="clear the local session")
    auth_commands.add_parser("whoami", help="show the current signed-in user")

    profile = commands.add_parser("profile", help="view or save traveller profile data")
    profile_commands = profile.add_subparsers(dest="profile_command", required=True)
    profile_commands.add_parser("show", help="show the signed-in user's profile")
    profile_save = profile_commands.add_parser("save", help="upsert profile JSON for signed-in user")
    profile_save.add_argument("--input", type=Path, required=True, help="TouristProfile JSON file")

    feedback = commands.add_parser("feedback", help="store traveller feedback in Supabase")
    feedback.add_argument("--activity", required=True)
    feedback.add_argument("--rating", required=True)
    feedback.add_argument("--stars", type=int, choices=range(1, 6))
    feedback.add_argument("--reason", required=True)
    feedback.add_argument("--sentiment", required=True)
    feedback.add_argument("--trip-id")

    run = commands.add_parser(
        "run",
        help="route a natural-language request through a complete supervisor workflow",
    )
    _add_natural_workflow_arguments(run, prompt_required=True)

    chat = commands.add_parser(
        "chat",
        help="start an interactive natural-language supervisor console",
    )
    _add_natural_workflow_arguments(chat, prompt_required=False)

    return parser


def _read_scenario(path: Path) -> BudgetScenario:
    """Load and validate a budget scenario from a UTF-8 JSON file."""
    if not path.is_file():
        raise ValueError(f"input file does not exist: {path}")
    return BudgetScenario.model_validate_json(path.read_text(encoding="utf-8"))


def _readable(response: BudgetGuardianResponse, currency: str) -> str:
    """Render a structured response as concise traveller-facing text."""
    decision = response.decision
    lines = [
        f"Status: {decision.status.value}",
        f"Proposed cost: {currency} {decision.proposed_cost}",
        f"Remaining budget: {currency} {decision.remaining_budget}",
        f"Emergency reserve: {currency} {decision.emergency_reserve}",
        "",
        response.explanation,
    ]
    if response.recommended_actions:
        lines.extend(["", "Recommended actions:"])
        lines.extend(f"- {action}" for action in response.recommended_actions)
    return "\n".join(lines)


def _read_commerce_request(path: Path) -> CommerceRequest:
    """Load a discriminated hotel or restaurant request from JSON."""
    if not path.is_file():
        raise ValueError(f"input file does not exist: {path}")
    return parse_commerce_request_json(path.read_text(encoding="utf-8"))


def _commerce_readable(response: CommerceResponse) -> str:
    """Render authoritative provider evidence and proposal status for a traveller."""
    lines = [
        f"Proposal: {response.proposal.proposal_id}",
        f"Status: {response.proposal.status}",
        f"External booking created: {str(response.proposal.external_booking_created).lower()}",
        "",
        response.explanation,
    ]
    for offer in response.evidence.hotel_offers:
        lines.extend(
            [
                "",
                f"Hotel: {offer.hotel_name}",
                f"Offer ID: {offer.offer_id}",
                f"Price: {offer.currency} {offer.total_price}",
            ]
        )
        if offer.image_url:
            lines.append(f"Image: {offer.image_url}")
    for restaurant in response.evidence.restaurants:
        lines.extend(["", f"Restaurant: {restaurant.name}", f"Place ID: {restaurant.place_id}"])
        if restaurant.official_website:
            lines.append(f"Website: {restaurant.official_website}")
        if restaurant.menu_prices:
            prices = ", ".join(
                f"{item.item_name} ({item.currency} {item.price})"
                for item in restaurant.menu_prices[:5]
            )
            lines.append(f"Official menu prices: {prices}")
        else:
            lines.append("Official menu prices: unavailable")
    if response.evidence.retrieval_notes:
        lines.extend(["", "Retrieval notes:"])
        lines.extend(f"- {note}" for note in response.evidence.retrieval_notes)
    if response.recommendations:
        lines.extend(["", "Recommendations:"])
        lines.extend(f"- {item}" for item in response.recommendations)
    return "\n".join(lines)


def _require_commerce_configuration(request: CommerceRequest) -> None:
    """Require exactly the provider credentials needed by this commerce request."""
    required = ["GEMINI_API_KEY", "CREWAI_MODEL", "GEOAPIFY_API_KEY", "SCRAPER_USER_AGENT"]
    if isinstance(request, HotelSearchRequest) and request.policy_question:
        required.extend(["PINECONE_API_KEY", "PINECONE_INDEX_HOST", "PINECONE_NAMESPACE"])
    missing = [name for name in required if not os.getenv(name, "").strip()]
    if missing:
        raise RuntimeError(f"Missing required configuration: {', '.join(missing)}")


def _require_supabase_configuration() -> None:
    from tourist_companion_ai.db.config import is_supabase_configured

    if not is_supabase_configured():
        raise RuntimeError("SUPABASE_URL and SUPABASE_ANON_KEY are required in .env")


def _require_llm_configuration() -> None:
    """Require the credentials used by LLM-backed specialist agents."""
    missing = [
        name
        for name in ("GEMINI_API_KEY", "CREWAI_MODEL")
        if not os.getenv(name, "").strip()
    ]
    if missing:
        raise RuntimeError(f"Missing required configuration: {', '.join(missing)}")


def _detect_workflow(prompt: str) -> str:
    """Select one documented supervisor workflow from explicit prompt signals."""
    text = prompt.lower()
    if any(
        term in text
        for term in (
            "too crowded",
            "feedback",
            "was bad",
            "didn't like",
            "rated",
            "stars",
            "/5",
            "out of 5",
        )
    ):
        return "feedback_learning"
    if any(
        term in text
        for term in (
            "heavy rain",
            "weather warning",
            "replan",
            "disruption",
            "spent too much",
            "over budget",
        )
    ):
        return "proactive_replanning"
    if any(term in text for term in ("hotel", "restaurant", "dinner", "lunch")):
        return "booking_budget"
    if any(term in text for term in ("plan", "trip", "itinerary")):
        return "initial_planning"
    raise ValueError(
        "could not determine a workflow; use --workflow with one of the documented modes"
    )


def _natural_commerce_request(
    prompt: str,
    *,
    check_in: date | None,
    check_out: date | None,
) -> CommerceRequest:
    """Parse a strict hotel or restaurant discovery prompt without inventing facts."""
    from hashlib import sha256

    from tourist_companion_ai.commerce_schemas import RestaurantSearchRequest

    text = prompt.strip()
    normalized = text.lower()
    request_id = f"prompt-{sha256(text.encode('utf-8')).hexdigest()[:12]}"
    price_match = re.search(r"(?:under|maximum|max)\s+lkr\s*([\d,]+(?:\.\d+)?)", normalized)
    price = Decimal(price_match.group(1).replace(",", "")) if price_match else None

    if "hotel" in normalized:
        if check_in is None or check_out is None:
            raise ValueError("hotel prompts require --check-in and --check-out")
        location_match = re.search(
            r"hotel\s+(?:in|near)\s+(.+?)(?=\s+(?:under|for|with|from|between)\b|[,.]|$)",
            normalized,
        )
        if not location_match:
            raise ValueError("hotel prompt must say 'hotel in <destination>'")
        people_match = re.search(r"for\s+(\d+)\s+(?:people|adults?|guests?)", normalized)
        adults = int(people_match.group(1)) if people_match else 1
        return HotelSearchRequest(
            request_id=request_id,
            destination=location_match.group(1).strip().title(),
            check_in_date=check_in,
            check_out_date=check_out,
            adults=adults,
            rooms=1,
            currency="LKR",
            max_nightly_rate=price,
        )

    location_match = re.search(
        r"(?:restaurant|dinner|lunch)(?:\s+options?)?\s+(?:in|near)\s+"
        r"(.+?)(?=\s+(?:under|for|with|serving)\b|[,.]|$)",
        normalized,
    )
    if not location_match:
        raise ValueError(
            "restaurant prompt must mention 'restaurant near <location>' or "
            "'dinner options near <location>'"
        )
    cuisines = [
        cuisine
        for cuisine in ("local", "asian", "indian", "thai", "vegan", "vegetarian")
        if cuisine in normalized
    ]
    return RestaurantSearchRequest(
        request_id=request_id,
        location=location_match.group(1).strip().title(),
        cuisine=cuisines,
        dietary_requirements=[item for item in ("vegan", "vegetarian") if item in normalized],
        currency="LKR",
        max_meal_price=price,
    )


def _workflow_readable(result: object) -> str:
    """Render the Communication Agent boundary from a supervisor result."""
    response = getattr(result, "user_message", None) or getattr(result, "feedback_prompt", None)
    if response is None:
        raise RuntimeError("supervisor workflow returned no communication response")
    lines = [response.message]
    if response.questions:
        lines.extend(["", *[f"- {question}" for question in response.questions]])
    if response.confirmation_required:
        lines.extend(["", "User confirmation required."])
    return "\n".join(lines)


def _execute_natural_workflow(args: argparse.Namespace) -> object:
    """Parse a prompt and execute its complete typed CrewAI supervisor flow."""
    workflow = _detect_workflow(args.prompt) if args.workflow == "auto" else args.workflow

    from tourist_companion_ai.agents.supervisor_agent import (
        BudgetContext,
        kickoff_booking_budget_flow,
        kickoff_feedback_learning_flow,
        kickoff_initial_planning_flow,
        kickoff_proactive_replanning_flow,
    )
    from tourist_companion_ai.schemas import TravellerType
    from tourist_companion_ai.tools.monitoring_replanning_engine import parse_monitoring_prompt
    from tourist_companion_ai.tools.planning_engine import parse_planning_prompt

    if workflow == "initial_planning":
        _require_llm_configuration()
        result = kickoff_initial_planning_flow(
            parse_planning_prompt(args.prompt),
            start_date=args.start_date or date.today(),
        )
    elif workflow == "booking_budget":
        request = _natural_commerce_request(
            args.prompt,
            check_in=args.check_in,
            check_out=args.check_out,
        )
        _require_commerce_configuration(request)
        if args.total_budget is None:
            raise ValueError("booking prompts require --total-budget for Budget Guardian validation")
        result = kickoff_booking_budget_flow(
            request,
            BudgetContext(
                total_budget=args.total_budget,
                already_spent=args.already_spent,
                emergency_reserve=args.emergency_reserve,
                currency="LKR",
            ),
            audience=TravellerType.FOREIGN,
        )
    elif workflow == "proactive_replanning":
        _require_llm_configuration()
        result = kickoff_proactive_replanning_flow(
            parse_monitoring_prompt(args.prompt, today=args.start_date or date.today()),
            audience=TravellerType.FOREIGN,
        )
    else:
        request = parse_monitoring_prompt(args.prompt, today=args.start_date or date.today())
        if request.feedback is None:
            raise ValueError("feedback workflow requires an explicit feedback statement")
        result = kickoff_feedback_learning_flow(request)

    return result


def _run_natural_workflow(args: argparse.Namespace) -> int:
    """Execute and print one natural-language supervisor workflow."""
    result = _execute_natural_workflow(args)
    print(result.model_dump_json(indent=2) if args.json else _workflow_readable(result))
    return 0


def _run_chat(args: argparse.Namespace, input_fn=None) -> int:
    """Run an LLM-backed persistent terminal conversation over supervisor workflows."""
    input_fn = input_fn or input
    pending_confirmation = False
    accepted_in_session = False
    history: list[dict[str, str]] = []
    session_context: dict | None = None
    _require_llm_configuration()
    print("TripLoop terminal chat")
    print("Every message is handled by the CrewAI communication agent. Use /quit to exit.\n")

    previous_logging_disable = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            while True:
                try:
                    prompt = input_fn("You> ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\nTripLoop> Goodbye.")
                    return 0

                if not prompt:
                    continue
                command = prompt.lower()
                if command in {"/quit", "/exit"}:
                    print("TripLoop> Goodbye.")
                    return 0
                try:
                    from tourist_companion_ai.agents.console_chat import (
                        present_console_result,
                        route_console_turn,
                    )

                    decision = route_console_turn(
                        prompt,
                        pending_confirmation=pending_confirmation,
                        accepted_in_session=accepted_in_session,
                        history=history,
                        session_context=session_context,
                    )
                    if decision.kind != "workflow":
                        print(f"TripLoop> {decision.message}\n")
                        history.extend(
                            [
                                {"role": "user", "message": prompt},
                                {"role": "assistant", "message": decision.message},
                            ]
                        )
                        if decision.kind in {"confirm", "reject"}:
                            pending_confirmation = False
                            accepted_in_session = decision.kind == "confirm"
                        continue

                    workflow_prompt = decision.resolved_request or prompt
                    if decision.workflow == "distance_cost":
                        from tourist_companion_ai.agents.distance_cost_agent import (
                            run_distance_cost_agent,
                        )
                        from tourist_companion_ai.schemas import DistanceCostRequest

                        result = run_distance_cost_agent(
                            DistanceCostRequest(
                                origin=decision.origin or "",
                                destination=decision.destination or "",
                            )
                        )
                    else:
                        args.prompt = workflow_prompt
                        args.workflow = decision.workflow
                        result = _execute_natural_workflow(args)
                    context = result.model_dump(mode="json")
                    session_context = {
                        "result_type": type(result).__name__,
                        "result": context,
                    }
                    accepted_in_session = False
                    presentation = present_console_result(workflow_prompt, context)
                    output = result.model_dump_json(indent=2) if args.json else presentation.message
                    if not args.json and presentation.questions:
                        output += "\n\n" + "\n".join(
                            f"- {question}" for question in presentation.questions
                        )
                    print(f"\nTripLoop> {output}\n")
                    history.extend(
                        [
                            {"role": "user", "message": prompt},
                            {"role": "assistant", "message": presentation.message},
                        ]
                    )
                    response = getattr(result, "user_message", None) or getattr(
                        result, "feedback_prompt", None
                    )
                    pending_confirmation = bool(
                        response and response.confirmation_required
                    )
                except (OSError, ValueError, ValidationError, RuntimeError, ImportError) as exc:
                    presentation = present_console_result(
                        prompt,
                        {"status": "request_validation_error", "error": str(exc)},
                    )
                    print(f"TripLoop> {presentation.message}\n")
                    history.extend(
                        [
                            {"role": "user", "message": prompt},
                            {"role": "assistant", "message": presentation.message},
                        ]
                    )
                except Exception as exc:
                    if not _is_gemini_api_error(exc):
                        raise
                    print(f"TripLoop> Error: {_gemini_error_message(exc)}\n")
    finally:
        logging.disable(previous_logging_disable)


def _is_gemini_api_error(exc: Exception) -> bool:
    """Identify Google GenAI provider errors without swallowing application bugs."""
    return exc.__class__.__module__ == "google.genai.errors"


def _gemini_error_message(exc: Exception) -> str:
    """Return a concise actionable message for a Gemini provider failure."""
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if status_code == 429 or "RESOURCE_EXHAUSTED" in str(exc):
        return (
            "Gemini API quota is exhausted (HTTP 429). Wait for the quota to reset "
            "or use a billing-enabled Gemini project. No fallback result was used."
        )
    return f"Gemini API request failed{f' (HTTP {status_code})' if status_code else ''}."


def _password_or_prompt(value: str | None) -> str:
    password = value or getpass.getpass("Password: ")
    if len(password) < 8:
        raise ValueError("password must be at least 8 characters")
    return password


def _run_auth(args: argparse.Namespace) -> int:
    from tourist_companion_ai.db.auth import login_user, logout_user, signup_user, whoami

    _require_supabase_configuration()
    if args.auth_command == "signup":
        session = signup_user(args.email, _password_or_prompt(args.password))
        print(f"Signed up as {session.email}")
        return 0
    if args.auth_command == "login":
        session = login_user(args.email, _password_or_prompt(args.password))
        print(f"Signed in as {session.email}")
        return 0
    if args.auth_command == "logout":
        logout_user()
        print("Signed out")
        return 0
    session = whoami()
    if session is None:
        print("Not signed in")
        return 1
    print(json.dumps({"user_id": session.user_id, "email": session.email}, indent=2))
    return 0


def _run_profile(args: argparse.Namespace) -> int:
    from tourist_companion_ai.db.auth import whoami
    from tourist_companion_ai.db.repositories import UserDataRepository

    _require_supabase_configuration()
    session = whoami()
    if session is None:
        raise RuntimeError("Not signed in. Run: tourist-companion auth login")
    repo = UserDataRepository()
    if args.profile_command == "show":
        profile = repo.get_profile(session.user_id)
        context = repo.get_user_context(session.user_id)
        print(
            json.dumps(
                {
                    "profile": profile.model_dump(mode="json") if profile else None,
                    "user_context": context or {},
                },
                indent=2,
            )
        )
        return 0
    profile = TouristProfile.model_validate_json(args.input.read_text(encoding="utf-8"))
    saved = repo.upsert_profile(profile.model_copy(update={"user_id": session.user_id}))
    print(saved.model_dump_json(indent=2))
    return 0


def _run_feedback(args: argparse.Namespace) -> int:
    from tourist_companion_ai.db.repositories import UserDataRepository

    _require_supabase_configuration()
    repo = UserDataRepository()
    feedback = UserFeedbackSignal(
        activity_or_location=args.activity,
        rating=args.rating,
        star_rating=args.stars,
        reason=args.reason,
        sentiment=args.sentiment,
    )
    repo.save_feedback(feedback, trip_id=args.trip_id)
    print("Feedback saved")
    return 0


def main(
    argv: Sequence[str] | None = None,
) -> int:
    """Run the selected CLI command and return a process-compatible exit code."""
    load_dotenv()
    args = _parser().parse_args(argv)
    try:
        if args.command == "auth":
            return _run_auth(args)
        if args.command == "profile":
            return _run_profile(args)
        if args.command == "feedback":
            return _run_feedback(args)
        if args.command == "chat":
            return _run_chat(args)
        if args.command == "run":
            return _run_natural_workflow(args)
        if args.command == "commerce":
            request = _read_commerce_request(args.input)
            _require_commerce_configuration(request)
            from tourist_companion_ai.agents.booking_commerce import run_booking_commerce

            response = run_booking_commerce(request)
            print(response.model_dump_json(indent=2) if args.json else _commerce_readable(response))
            return 0

        scenario = _read_scenario(args.input)
        if not os.getenv("GEMINI_API_KEY"):
            raise RuntimeError("GEMINI_API_KEY is missing; add it to .env or the environment")
        if not os.getenv("CREWAI_MODEL"):
            raise RuntimeError("CREWAI_MODEL is missing; add it to .env or the environment")
        from tourist_companion_ai.agents.budget_guardian import run_budget_guardian

        response = run_budget_guardian(scenario)
        print(
            response.model_dump_json(indent=2)
            if args.json
            else _readable(response, scenario.currency)
        )
        return 0
    except (OSError, ValueError, ValidationError, RuntimeError, ImportError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        if not _is_gemini_api_error(exc):
            raise
        print(f"error: {_gemini_error_message(exc)}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())


def cli_entry() -> None:
    """Console script entry point installed by pip."""
    raise SystemExit(main())
