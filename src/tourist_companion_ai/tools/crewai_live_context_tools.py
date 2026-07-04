"""CrewAI adapters for live context and risk tools."""

from __future__ import annotations

from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, ConfigDict

from tourist_companion_ai.schemas import LiveContextRiskRequest
from tourist_companion_ai.tools.live_context_engine import (
    evaluate_live_context_risk,
    get_attraction_status,
    get_culture_etiquette,
    get_event_festival_context,
    get_safety_advisory,
    get_transport_disruption,
    get_weather_context,
)


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RiskRequestInput(ToolInput):
    request: LiveContextRiskRequest


class WeatherTool(BaseTool):
    name: str = "check_weather"
    description: str = "Checks mock weather conditions for a location and date."
    args_schema: Type[BaseModel] = RiskRequestInput

    def _run(self, request: LiveContextRiskRequest) -> str:
        return get_weather_context(request).model_dump_json()


class SafetyAdvisoryTool(BaseTool):
    name: str = "check_safety_advisory"
    description: str = "Checks mock safety advisories for a location and activity."
    args_schema: Type[BaseModel] = RiskRequestInput

    def _run(self, request: LiveContextRiskRequest) -> str:
        return get_safety_advisory(request).model_dump_json()


class AttractionStatusTool(BaseTool):
    name: str = "check_attraction_status"
    description: str = "Checks mock attraction opening/suitability status."
    args_schema: Type[BaseModel] = RiskRequestInput

    def _run(self, request: LiveContextRiskRequest) -> str:
        return get_attraction_status(request).model_dump_json()


class TransportDisruptionTool(BaseTool):
    name: str = "check_transport_disruption"
    description: str = "Checks mock transport route disruptions for the date/location."
    args_schema: Type[BaseModel] = RiskRequestInput

    def _run(self, request: LiveContextRiskRequest) -> str:
        return get_transport_disruption(request).model_dump_json()


class EventFestivalTool(BaseTool):
    name: str = "check_event_festival"
    description: str = "Checks mock event/festival impacts for the date/location."
    args_schema: Type[BaseModel] = RiskRequestInput

    def _run(self, request: LiveContextRiskRequest) -> str:
        return get_event_festival_context(request).model_dump_json()


class CultureEtiquetteRAGTool(BaseTool):
    name: str = "retrieve_culture_etiquette"
    description: str = "Retrieves RAG-backed Sri Lankan cultural etiquette guidance."
    args_schema: Type[BaseModel] = RiskRequestInput

    def _run(self, request: LiveContextRiskRequest) -> str:
        return get_culture_etiquette(request).model_dump_json()


class LiveContextRiskEvaluationTool(BaseTool):
    name: str = "evaluate_live_context_risk"
    description: str = (
        "Combines weather, safety, attraction, transport, event, and etiquette "
        "findings into a final risk decision."
    )
    args_schema: Type[BaseModel] = RiskRequestInput

    def _run(self, request: LiveContextRiskRequest) -> str:
        return evaluate_live_context_risk(request).model_dump_json()
