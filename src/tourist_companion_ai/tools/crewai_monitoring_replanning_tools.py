"""CrewAI adapters for monitoring and proactive replanning tools."""

from __future__ import annotations

from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, ConfigDict

from tourist_companion_ai.schemas import MonitoringReplanRequest
from tourist_companion_ai.tools.monitoring_replanning_engine import (
    create_replan_notification,
    evaluate_monitoring_replan,
    get_budget_status,
    get_trip_progress,
    propose_replan,
    record_feedback_signal,
)


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReplanRequestInput(ToolInput):
    request: MonitoringReplanRequest


class TripIdInput(ToolInput):
    trip_id: str


class TripProgressTool(BaseTool):
    name: str = "get_trip_progress"
    description: str = "Reads mock trip progress for the active itinerary."
    args_schema: Type[BaseModel] = TripIdInput

    def _run(self, trip_id: str) -> str:
        return get_trip_progress(trip_id).model_dump_json()


class FeedbackTool(BaseTool):
    name: str = "record_feedback_signal"
    description: str = "Extracts user feedback that should affect future planning."
    args_schema: Type[BaseModel] = ReplanRequestInput

    def _run(self, request: MonitoringReplanRequest) -> str:
        feedback = record_feedback_signal(request)
        return feedback.model_dump_json() if feedback is not None else "{}"


class BudgetStatusTool(BaseTool):
    name: str = "get_budget_status"
    description: str = "Reads mock budget status for the active trip."
    args_schema: Type[BaseModel] = TripIdInput

    def _run(self, trip_id: str) -> str:
        return get_budget_status(trip_id).model_dump_json()


class ReplanningTool(BaseTool):
    name: str = "propose_replan"
    description: str = "Generates replan alternatives from progress, feedback, risk, or budget signals."
    args_schema: Type[BaseModel] = ReplanRequestInput

    def _run(self, request: MonitoringReplanRequest) -> str:
        proposal, _template = propose_replan(request)
        return proposal.model_dump_json()


class NotificationTool(BaseTool):
    name: str = "create_replan_notification"
    description: str = "Creates a user-facing notification for a proposed itinerary update."
    args_schema: Type[BaseModel] = ReplanRequestInput

    def _run(self, request: MonitoringReplanRequest) -> str:
        response = evaluate_monitoring_replan(request)
        return create_replan_notification(response).model_dump_json()


class ItineraryUpdateTool(BaseTool):
    name: str = "build_itinerary_update"
    description: str = "Builds the concrete itinerary update for affected days."
    args_schema: Type[BaseModel] = ReplanRequestInput

    def _run(self, request: MonitoringReplanRequest) -> str:
        response = evaluate_monitoring_replan(request)
        return response.itinerary_update.model_dump_json()


class MonitoringReplanEvaluationTool(BaseTool):
    name: str = "evaluate_monitoring_replan"
    description: str = "Combines progress, feedback, budget, risk, notification, and update tools."
    args_schema: Type[BaseModel] = ReplanRequestInput

    def _run(self, request: MonitoringReplanRequest) -> str:
        return evaluate_monitoring_replan(request).model_dump_json()
