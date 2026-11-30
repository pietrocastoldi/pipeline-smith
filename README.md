# pipeline-smith

A portable Python toolkit for data pipeline development on Palantir Foundry.

To install it in a Foundry code repository:

1. Add `external-python-pypi` under **Settings → Libraries**.
2. Add `pipeline-smith` as a pip dependency, then `import pipeline_smith`.

---

## 1. LLM calls

`pipeline_smith.llm` wraps Foundry-hosted LLM providers behind a uniform interface so you can swap models without changing calling code.

### Single call

```python
from pipeline_smith.llm import call_llm

response = call_llm(model=model, prompt="Great product!", system_prompt="Classify sentiment.")
print(response.answer)          # model's response text
print(response.elapsed_seconds) # time taken
print(response.error)           # None on success, error message on failure
```

### Batch call (parallel)

```python
from pipeline_smith.llm import call_llm_batch

responses = call_llm_batch(
    model=model,
    prompts=["Great product!", "Terrible service.", "It was okay."],
    system_prompt="Classify sentiment.",
    max_workers=8,
)
for r in responses:
    print(r.input_value, "->", r.answer)
```

### Usage in a Foundry transform

```python
from dataclasses import asdict
from transforms.api import transform, Input, Output
from palantir_models.transforms import OpenAiGptChatLanguageModelInput
from palantir_models.models import OpenAiGptChatLanguageModel
from pipeline_smith.llm import call_llm_batch

@transform(
    data=Input("..."),
    model=OpenAiGptChatLanguageModelInput("ri.language-model-service..language-model.gpt-5-1"),
    output=Output("..."),
)
def compute(ctx, data, model: OpenAiGptChatLanguageModel, output):
    df = data.pandas()
    responses = call_llm_batch(
        model=model,
        prompts=df["text"].tolist(),
        system_prompt="Classify sentiment.",
        max_workers=8,
    )
    responses_df = ctx.spark_session.createDataFrame([asdict(response) for response in responses])
    output.write_dataframe(responses_df)
```

### Adding a new model provider

In `service.py`, add the model class to `_supported_types` and an `isinstance` branch in `_execute_call`.

---

## 2. Schedule build input code setup

A schedule scoped as a connection build needs a build input upstream of every transform in the project and a build target downstream of every one. Both ends come from the project's `pipeline.py`:

- `pipeline_smith.schedule.find_transform_instances(package)` returns every transform output in a package, to feed a `schedule_build_target` transform that takes them all as inputs.
- `pipeline_smith.schedule.add_schedule_build_input(pipeline, alias)` gives every discovered transform a hand-made dataset as an extra `Input` its compute function never sees, so that one dataset sits upstream of the whole project. Usage and the schedule setup are in its docstring.
