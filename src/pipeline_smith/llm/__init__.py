"""
Wrapper around Palantir Foundry's Language Model Service.

Handles request building, retries with exponential backoff, and optional
token-based rate limiting — so callers just pass a model + prompt(s) and get
back results.

Public API:
    call_llm(model, prompt, system_prompt=None, **kwargs) -> LLMResponse
    call_llm_batch(model, prompts, system_prompt=None, max_workers=10, tokens_per_minute=None, **kwargs) -> list[LLMResponse]

Usage in a Foundry transform::

    from dataclasses import asdict
    from transforms.api import transform, Input, Output
    from palantir_models.transforms import OpenAiGptChatLanguageModelInput
    from palantir_models.models import OpenAiGptChatLanguageModel
    from pipeline_smith.llm import call_llm_batch

    COLUMN = "review_text"
    SYSTEM_PROMPT = "Classify the sentiment as positive, negative, or neutral. Answer with a single word."

    @transform(
        reviews=Input("ri.foundry.main.dataset.xxx"),
        model=OpenAiGptChatLanguageModelInput("ri.language-model-service..language-model.gpt-5-1"),
        output=Output("ri.foundry.main.dataset.yyy"),
    )
    def compute_sentiment(ctx, reviews, model: OpenAiGptChatLanguageModel, output):
        reviews_df = reviews.dataframe()

        # Deduplicate to avoid redundant LLM calls
        unique_values = reviews_df.select(COLUMN).distinct().rdd.flatMap(lambda row: row).collect()

        # Batch call on unique values only
        responses = call_llm_batch(
            model, unique_values,
            system_prompt=SYSTEM_PROMPT,
            max_workers=8,
            tokens_per_minute=80_000,
        )

        # Convert responses to a Spark DataFrame and join back
        lookup = ctx.spark_session.createDataFrame([asdict(r) for r in responses])
        lookup = lookup.withColumnRenamed("input_value", COLUMN)
        result_df = reviews_df.join(lookup, on=COLUMN, how="left")
        output.write_dataframe(result_df)
"""

from pipeline_smith.llm.response import LLMResponse
from pipeline_smith.llm.service import call_llm, call_llm_batch

__all__ = ["call_llm", "call_llm_batch", "LLMResponse"]
