import json
import logging
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional, Union

from pipeline_smith.llm.rate_limiter import RateLimiter
from pipeline_smith.llm.response import LLMResponse, estimate_tokens

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3  # 1 initial try + 2 retries
RETRY_BACKOFF_SECONDS = [1, 2]  # exponential backoff base: 1s, 2s
JITTER_MAX_SECONDS = 1.0  # random jitter added to each retry wait


def _supported_types() -> tuple:
    """The Foundry model classes call_llm accepts.

    Imported here rather than at module level so that importing pipeline_smith.llm
    works in a repository without palantir_models installed: the LLM libraries are
    only required once a call is actually made.
    """
    from palantir_models.models import OpenAiGptChatLanguageModel, GenericCompletionLanguageModel

    return (OpenAiGptChatLanguageModel, GenericCompletionLanguageModel)


def _execute_call(model, prompt, system_prompt, **kwargs):
    """Build the request, execute, and extract the answer based on model type."""
    from palantir_models.models import OpenAiGptChatLanguageModel, GenericCompletionLanguageModel
    from language_model_service_api.languagemodelservice_api_completion_v3 import (
        GptChatCompletionRequest,
        GenericCompletionRequest,
    )
    from language_model_service_api.languagemodelservice_api import ChatMessage, ChatMessageRole

    if isinstance(model, OpenAiGptChatLanguageModel):
        messages = []
        if system_prompt is not None:
            messages.append(ChatMessage(ChatMessageRole.SYSTEM, system_prompt))
        messages.append(ChatMessage(ChatMessageRole.USER, prompt))
        response = model.create_chat_completion(GptChatCompletionRequest(messages, **kwargs))
        return response.choices[0].message.content

    if isinstance(model, GenericCompletionLanguageModel):
        full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
        response = model.create_completion(GenericCompletionRequest(full_prompt, **kwargs))
        return response.completion

    raise TypeError(
        f"Unsupported model type: {type(model).__name__}. "
        f"Supported: {', '.join(t.__name__ for t in _supported_types())}"
    )


def call_llm(
    model,
    prompt: str,
    system_prompt: Optional[str] = None,
    request_rate_limiter: Optional[RateLimiter] = None,
    **kwargs,
) -> LLMResponse:
    """
    Call any supported LLM with a single prompt.

    Auto-dispatches based on model type:
    - OpenAiGptChatLanguageModel: sends system + user messages via create_chat_completion.
    - GenericCompletionLanguageModel: sends a single prompt via create_completion.

    Parameters
    ----------
    model
        A Foundry model object (OpenAiGptChatLanguageModel or GenericCompletionLanguageModel).
    prompt : str
        The user prompt / main input to send to the model.
    system_prompt : str, optional
        System-level instruction. For chat models, sent as a SYSTEM message.
        For generic models, prepended to the prompt.
    request_rate_limiter : RateLimiter, optional
        Requests-per-minute limiter shared across calls. Every attempt, retries included, takes a
        slot from it, and a rate-limit rejection marks it full so no call starts until the minute passes.
    **kwargs
        Extra keyword arguments forwarded to the request constructor
        (e.g. temperature=0, max_tokens=1000).

    Returns
    -------
    LLMResponse
    """
    # Fail fast on unsupported model type
    if not isinstance(model, _supported_types()):
        raise TypeError(
            f"Unsupported model type: {type(model).__name__}. "
            f"Supported: {', '.join(t.__name__ for t in _supported_types())}"
        )

    input_tokens = estimate_tokens(prompt)
    if system_prompt:
        input_tokens += estimate_tokens(system_prompt)
    last_error = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        if request_rate_limiter is not None:
            request_rate_limiter.wait_and_consume(1)
        start = time.monotonic()
        try:
            answer = _execute_call(model, prompt, system_prompt, **kwargs)
            elapsed = time.monotonic() - start
            output_tokens = estimate_tokens(answer)
            logger.info(f"LLM call completed in {elapsed:.2f}s ({input_tokens}+{output_tokens} tokens)")
            return LLMResponse(
                input_value=prompt,
                answer=answer,
                elapsed_seconds=elapsed,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
        except (RuntimeError, OSError, ConnectionError) as exc:
            elapsed = time.monotonic() - start
            last_error = exc
            rate_limited = "ratelimitsexceeded" in str(exc).lower()
            if rate_limited and request_rate_limiter is not None:
                request_rate_limiter.fill()
            if attempt < MAX_ATTEMPTS:
                if rate_limited and request_rate_limiter is not None:
                    logger.warning(
                        f"LLM call rate-limited (attempt {attempt}/{MAX_ATTEMPTS}): {exc}, "
                        f"retrying when the request window frees up"
                    )
                    continue
                wait = RETRY_BACKOFF_SECONDS[attempt - 1] + random.uniform(0, JITTER_MAX_SECONDS)
                logger.warning(f"LLM call failed (attempt {attempt}/{MAX_ATTEMPTS}): {exc}, retrying in {wait:.1f}s")
                time.sleep(wait)

    logger.error(f"LLM call failed after {MAX_ATTEMPTS} attempts (last attempt {elapsed:.2f}s): {last_error}")
    return LLMResponse(
        input_value=prompt,
        answer=None,
        elapsed_seconds=elapsed,
        input_tokens=input_tokens,
        error=str(last_error),
    )


def call_llm_batch(
    model,
    prompts: List[Union[str, dict]],
    system_prompt: Optional[str] = None,
    max_workers: int = 10,
    tokens_per_minute: Optional[int] = None,
    requests_per_minute: Optional[int] = None,
    **kwargs,
) -> List[LLMResponse]:
    """
    Call any supported LLM in parallel for a list of prompts.

    Parameters
    ----------
    model
        A Foundry model object (OpenAiGptChatLanguageModel or GenericCompletionLanguageModel).
    prompts
        The prompts to process. A dict is sent as JSON, and its response carries the dict as input_value.
    system_prompt
        System-level instruction passed to each call.
    max_workers
        Number of parallel threads (default 10).
    tokens_per_minute
        Maximum tokens per minute across all threads. None (default) disables rate limiting.
    requests_per_minute
        Maximum calls started per minute across all threads, for a model whose quota counts
        requests. Retries inside a call are not counted. None (default) disables it.
    **kwargs
        Extra keyword arguments forwarded to the request constructor
        (e.g. temperature=0, max_tokens=1000).

    Returns
    -------
    Results in the same order as the input prompts.
    """
    if not isinstance(model, _supported_types()):
        raise TypeError(
            f"Unsupported model type: {type(model).__name__}. "
            f"Supported: {', '.join(t.__name__ for t in _supported_types())}"
        )

    logger.info(f"Starting batch LLM call: {len(prompts)} prompts, {max_workers} at a time")
    rate_limiter = RateLimiter(tokens_per_minute) if tokens_per_minute is not None else None
    # The sliding window counts any unit: one per call makes it a requests-per-minute limit.
    request_rate_limiter = (
        RateLimiter(requests_per_minute, unit="requests") if requests_per_minute is not None else None
    )
    system_tokens = estimate_tokens(system_prompt) if system_prompt else 0
    results: List[Optional[LLMResponse]] = [None] * len(prompts)

    def _rate_limited_call(prompt: Union[str, dict]) -> LLMResponse:
        prompt_text = json.dumps(prompt) if isinstance(prompt, dict) else prompt
        if rate_limiter is not None:
            estimated_input_tokens = system_tokens + estimate_tokens(prompt_text)
            rate_limiter.wait_and_consume(estimated_input_tokens)
        response = call_llm(model, prompt_text, system_prompt, request_rate_limiter=request_rate_limiter, **kwargs)
        if rate_limiter is not None and response.output_tokens > 0:
            rate_limiter.record(response.output_tokens)
        response.input_value = prompt
        return response

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_position = {
            executor.submit(_rate_limited_call, prompt): position
            for position, prompt in enumerate(prompts)
        }
        completed = 0
        errors = 0
        for future in as_completed(future_to_position):
            position = future_to_position[future]
            results[position] = future.result()
            completed += 1
            if results[position].error is not None:
                errors += 1
            logger.info(
                f"Batch progress: {completed}/{len(prompts)} done, "
                f"{min(max_workers, len(prompts) - completed)} in flight, {errors} errors so far"
            )

    succeeded = sum(1 for r in results if r.error is None)
    total_input_tokens = sum(r.input_tokens for r in results)
    total_output_tokens = sum(r.output_tokens for r in results)
    logger.info(
        f"Batch complete: {succeeded}/{len(results)} succeeded, "
        f"{total_input_tokens} input + {total_output_tokens} output tokens"
    )
    return results
