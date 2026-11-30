import unittest
from unittest.mock import MagicMock, patch

from llm_stubs import (
    StubGenericVisionCompletionLanguageModel,
    mock_chat_model,
)
from pipeline_smith.llm import call_llm_batch


class TestCallLLMBatch(unittest.TestCase):

    @patch("pipeline_smith.llm.service.time.sleep")
    def test_all_prompts_get_a_response(self, mock_sleep):
        prompts = [f"prompt_{i}" for i in range(10)]

        model = mock_chat_model("answer")

        results = call_llm_batch(
            model=model,
            prompts=prompts,
            system_prompt="sys",
            tokens_per_minute=100_000,
            max_workers=4,
        )
        self.assertEqual(
            {r.input_value for r in results},
            set(prompts),
        )

    @patch("pipeline_smith.llm.service.time.sleep")
    def test_empty_input(self, mock_sleep):
        model = mock_chat_model("answer")
        self.assertEqual(
            call_llm_batch(
                model=model,
                prompts=[],
                system_prompt="sys",
                tokens_per_minute=100_000,
            ),
            [],
        )

    @patch("pipeline_smith.llm.service.random.uniform", return_value=0)
    @patch("pipeline_smith.llm.service.time.sleep")
    def test_partial_failures(self, mock_sleep, _mock_jitter):
        fail_prompts = {"prompt_1", "prompt_2", "prompt_4"}

        def side_effect(request):
            user_msg = request.messages[-1].content
            if user_msg in fail_prompts:
                raise RuntimeError(f"fail:{user_msg}")
            choice = MagicMock()
            choice.message.content = f"ok:{user_msg}"
            resp = MagicMock()
            resp.choices = [choice]
            return resp

        model = mock_chat_model()
        model.create_chat_completion.side_effect = side_effect

        prompts = [f"prompt_{i}" for i in range(5)]
        results = call_llm_batch(
            model=model,
            prompts=prompts,
            system_prompt="sys",
            tokens_per_minute=100_000,
            max_workers=2,
        )

        self.assertEqual(len(results), 5)
        results_by_prompt = {r.input_value: r for r in results}
        for prompt in fail_prompts:
            self.assertIsNotNone(results_by_prompt[prompt].error)
        for prompt in set(prompts) - fail_prompts:
            self.assertEqual(results_by_prompt[prompt].answer, f"ok:{prompt}")

    def test_requests_per_minute_spaces_calls_across_minutes(self):
        fake_time = [0.0]
        start_times = []

        def answer(request):
            start_times.append(fake_time[0])
            choice = MagicMock()
            choice.message.content = "ok"
            response = MagicMock()
            response.choices = [choice]
            return response

        def mock_sleep(seconds):
            fake_time[0] += seconds

        model = mock_chat_model()
        model.create_chat_completion.side_effect = answer

        with patch("pipeline_smith.llm.rate_limiter.time.monotonic", side_effect=lambda: fake_time[0]), \
             patch("pipeline_smith.llm.rate_limiter.time.sleep", side_effect=mock_sleep):
            call_llm_batch(
                model=model,
                prompts=[f"prompt_{i}" for i in range(6)],
                max_workers=1,
                requests_per_minute=4,
            )

        self.assertEqual(start_times, [0.0, 0.0, 0.0, 0.0, 60.0, 60.0])

    @patch("pipeline_smith.llm.service.time.sleep")
    def test_rate_limit_rejection_pauses_the_batch(self, mock_sleep):
        """A rejection holds every later call, the rejected call's retry included, until the oldest request
        of the last minute drops out."""
        fake_time = [0.0]
        start_times = []

        def answer(request):
            start_times.append(fake_time[0])
            if len(start_times) == 2:
                raise OSError("400 Client Error. ErrorName: 'LanguageModelService:RateLimitsExceeded'")
            choice = MagicMock()
            choice.message.content = "ok"
            response = MagicMock()
            response.choices = [choice]
            return response

        def mock_sleep_limiter(seconds):
            fake_time[0] += seconds

        model = mock_chat_model()
        model.create_chat_completion.side_effect = answer

        with patch("pipeline_smith.llm.rate_limiter.time.monotonic", side_effect=lambda: fake_time[0]), \
             patch("pipeline_smith.llm.rate_limiter.time.sleep", side_effect=mock_sleep_limiter):
            results = call_llm_batch(
                model=model,
                prompts=[f"prompt_{i}" for i in range(3)],
                max_workers=1,
                requests_per_minute=4,
            )

        self.assertEqual(start_times, [0.0, 0.0, 60.0, 60.0])
        self.assertTrue(all(result.error is None for result in results))
        mock_sleep.assert_not_called()

    def test_rejects_wrong_model_type(self):
        model = StubGenericVisionCompletionLanguageModel()
        with self.assertRaises(TypeError):
            call_llm_batch(
                model=model,
                prompts=["q1", "q2"],
                tokens_per_minute=100_000,
            )


if __name__ == "__main__":
    unittest.main()
