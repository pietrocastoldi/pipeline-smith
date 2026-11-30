import unittest
from unittest.mock import patch

from llm_stubs import (
    StubGenericVisionCompletionLanguageModel,
    mock_chat_model,
    mock_chat_model_failing,
    mock_generic_model,
)
from pipeline_smith.llm import call_llm


class TestCallLLM(unittest.TestCase):

    def test_chat_model_success(self):
        model = mock_chat_model("negative")
        result = call_llm(
            model=model,
            prompt="Terrible product.",
            system_prompt="Classify sentiment.",
        )
        self.assertEqual(result.answer, "negative")
        self.assertEqual(result.input_value, "Terrible product.")

    def test_chat_model_without_system_prompt(self):
        model = mock_chat_model("hello")
        result = call_llm(model=model, prompt="Hi there")
        self.assertEqual(result.answer, "hello")

    @patch("pipeline_smith.llm.service.random.uniform", return_value=0)
    @patch("pipeline_smith.llm.service.time.sleep")
    def test_chat_transient_error_is_retried(self, mock_sleep, _mock_jitter):
        model = mock_chat_model_failing(
            RuntimeError("transient"),
            fail_count=1,
        )
        result = call_llm(
            model=model,
            prompt="prompt",
            system_prompt="sys",
        )
        self.assertIsNotNone(result.answer)

    @patch("pipeline_smith.llm.service.random.uniform", return_value=0)
    @patch("pipeline_smith.llm.service.time.sleep")
    def test_chat_permanent_error_returns_error(self, mock_sleep, _mock_jitter):
        model = mock_chat_model_failing(
            RuntimeError("permanent failure"),
            fail_count=999,
        )
        result = call_llm(
            model=model,
            prompt="prompt",
            system_prompt="sys",
        )
        self.assertIn("permanent failure", result.error)

    def test_generic_model_success(self):
        model = mock_generic_model("negative")
        result = call_llm(model=model, prompt="Terrible product.")
        self.assertEqual(result.answer, "negative")
        self.assertEqual(result.input_value, "Terrible product.")

    def test_generic_model_with_system_prompt_prepends(self):
        model = mock_generic_model("answer")
        call_llm(
            model=model,
            prompt="question",
            system_prompt="You are helpful.",
        )
        req = model.create_completion.call_args[0][0]
        self.assertIn("You are helpful.", req.prompt)
        self.assertIn("question", req.prompt)

    def test_chat_model_forwards_kwargs_to_request(self):
        model = mock_chat_model("ok")
        call_llm(model=model, prompt="hi", system_prompt="sys", temperature=0, max_tokens=100)
        req = model.create_chat_completion.call_args[0][0]
        self.assertEqual(req.kwargs, {"temperature": 0, "max_tokens": 100})

    def test_generic_model_forwards_kwargs_to_request(self):
        model = mock_generic_model("ok")
        call_llm(model=model, prompt="hi", temperature=0.5)
        req = model.create_completion.call_args[0][0]
        self.assertEqual(req.kwargs, {"temperature": 0.5})

    def test_rejects_unsupported_model_type(self):
        model = StubGenericVisionCompletionLanguageModel()
        with self.assertRaises(TypeError) as ctx:
            call_llm(model=model, prompt="prompt")
        self.assertIn("StubGenericVisionCompletionLanguageModel", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
