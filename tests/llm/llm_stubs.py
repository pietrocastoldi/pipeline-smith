"""Stub classes, mock factories, and SDK module bootstrap for LLM tests."""
import types
from unittest.mock import MagicMock


class StubOpenAiGptChatLanguageModel:
    pass


class StubGptChatCompletionRequest:
    def __init__(self, messages, **kwargs):
        self.messages = messages
        self.kwargs = kwargs


class StubChatMessage:
    def __init__(self, role, content):
        self.role = role
        self.content = content


class StubChatMessageRole:
    SYSTEM = "SYSTEM"
    USER = "USER"


class StubGenericCompletionLanguageModel:
    pass


class StubGenericCompletionRequest:
    def __init__(self, prompt, **kwargs):
        self.prompt = prompt
        self.kwargs = kwargs


class StubGenericVisionCompletionLanguageModel:
    pass


def _build_llm_stub_modules():
    """Return a dict of stub modules for the Palantir LLM SDK."""
    module_names = [
        "palantir_models",
        "palantir_models.models",
        "palantir_models.transforms",
        "language_model_service_api",
        "language_model_service_api.languagemodelservice_api_completion_v3",
        "language_model_service_api.languagemodelservice_api",
    ]
    modules = {name: types.ModuleType(name) for name in module_names}

    modules["palantir_models.models"].OpenAiGptChatLanguageModel = StubOpenAiGptChatLanguageModel
    modules["palantir_models.models"].GenericCompletionLanguageModel = StubGenericCompletionLanguageModel
    modules["palantir_models.models"].GenericVisionCompletionLanguageModel = StubGenericVisionCompletionLanguageModel
    modules["palantir_models.transforms"].GenericCompletionLanguageModelInput = MagicMock
    modules["palantir_models.transforms"].GenericVisionCompletionLanguageModelInput = MagicMock
    modules["language_model_service_api.languagemodelservice_api_completion_v3"].GptChatCompletionRequest = (
        StubGptChatCompletionRequest
    )
    modules["language_model_service_api.languagemodelservice_api_completion_v3"].GenericCompletionRequest = (
        StubGenericCompletionRequest
    )
    modules["language_model_service_api.languagemodelservice_api"].ChatMessage = StubChatMessage
    modules["language_model_service_api.languagemodelservice_api"].ChatMessageRole = StubChatMessageRole

    return modules


import sys
sys.modules.update(_build_llm_stub_modules())


def mock_chat_model(answer_text="some answer"):
    """Create a mock OpenAiGptChatLanguageModel that returns *answer_text*."""
    model = StubOpenAiGptChatLanguageModel()
    choice = MagicMock()
    choice.message.content = answer_text
    response = MagicMock()
    response.choices = [choice]
    model.create_chat_completion = MagicMock(return_value=response)
    return model


def mock_chat_model_failing(exception, fail_count=999):
    """Create a model that raises for the first *fail_count* calls, then succeeds."""
    model = StubOpenAiGptChatLanguageModel()
    call_counter = {"n": 0}

    def side_effect(request):
        call_counter["n"] += 1
        if call_counter["n"] <= fail_count:
            raise exception
        choice = MagicMock()
        choice.message.content = "recovered answer"
        resp = MagicMock()
        resp.choices = [choice]
        return resp

    model.create_chat_completion = MagicMock(side_effect=side_effect)
    return model


def mock_generic_model(answer_text="some answer"):
    """Create a mock GenericCompletionLanguageModel that returns *answer_text*."""
    model = StubGenericCompletionLanguageModel()
    response = MagicMock()
    response.completion = answer_text
    model.create_completion = MagicMock(return_value=response)
    return model


def mock_generic_model_failing(exception, fail_count=999):
    """Create a GenericCompletionLanguageModel that raises for the first *fail_count* calls, then succeeds."""
    model = StubGenericCompletionLanguageModel()
    call_counter = {"n": 0}

    def side_effect(request):
        call_counter["n"] += 1
        if call_counter["n"] <= fail_count:
            raise exception
        resp = MagicMock()
        resp.completion = "recovered answer"
        return resp

    model.create_completion = MagicMock(side_effect=side_effect)
    return model
