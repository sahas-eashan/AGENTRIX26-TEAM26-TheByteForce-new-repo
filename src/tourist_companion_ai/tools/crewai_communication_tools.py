"""CrewAI adapters for communication tools."""

from __future__ import annotations

from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, ConfigDict, Field

from tourist_companion_ai.schemas import CommunicationRequest
from tourist_companion_ai.tools.communication_engine import (
    ask_quick_questions,
    build_feedback_form,
    compose_chat_message,
    compose_communication_response,
    format_alert_message,
    prepare_voice_script,
    translate_message,
)


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CommunicationRequestInput(ToolInput):
    request: CommunicationRequest


class TranslationInput(ToolInput):
    message: str = Field(min_length=1)
    language: str = Field(default="en", min_length=2)


class ChatTool(BaseTool):
    name: str = "compose_chat_message"
    description: str = "Converts internal agent output into a clear chat message."
    args_schema: Type[BaseModel] = CommunicationRequestInput

    def _run(self, request: CommunicationRequest) -> str:
        return compose_chat_message(request).model_dump_json()


class VoiceTool(BaseTool):
    name: str = "prepare_voice_script"
    description: str = "Formats the same message as a short voice-friendly script."
    args_schema: Type[BaseModel] = CommunicationRequestInput

    def _run(self, request: CommunicationRequest) -> str:
        return prepare_voice_script(request)


class TranslationTool(BaseTool):
    name: str = "translate_message"
    description: str = "Applies mock translation to a message when language is not English."
    args_schema: Type[BaseModel] = TranslationInput

    def _run(self, message: str, language: str = "en") -> str:
        return translate_message(message, language)


class QuickQuestionTool(BaseTool):
    name: str = "ask_quick_questions"
    description: str = "Builds short feedback questions without changing the itinerary."
    args_schema: Type[BaseModel] = CommunicationRequestInput

    def _run(self, request: CommunicationRequest) -> str:
        return "\n".join(ask_quick_questions(request))


class AlertMessageTool(BaseTool):
    name: str = "format_alert_message"
    description: str = "Formats risk or replan alerts for the traveller."
    args_schema: Type[BaseModel] = CommunicationRequestInput

    def _run(self, request: CommunicationRequest) -> str:
        return format_alert_message(request).model_dump_json()


class FeedbackFormTool(BaseTool):
    name: str = "build_feedback_form"
    description: str = "Creates a short feedback form from activity context."
    args_schema: Type[BaseModel] = CommunicationRequestInput

    def _run(self, request: CommunicationRequest) -> str:
        return build_feedback_form(request).model_dump_json()


class CommunicationEvaluationTool(BaseTool):
    name: str = "compose_communication_response"
    description: str = "Final communication formatter that presents, translates, or asks questions."
    args_schema: Type[BaseModel] = CommunicationRequestInput

    def _run(self, request: CommunicationRequest) -> str:
        return compose_communication_response(request).model_dump_json()
