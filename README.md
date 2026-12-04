# pipeline-smith

A portable Python toolkit for data pipeline development on Palantir Foundry.

## Install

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

---

## 2. Schedule build input code setup

A schedule scoped as a connection build needs a build input upstream of every transform in the project and a build target downstream of every one. With both in place, a connection build from `schedule_build_input` to `schedule_build_target` covers the project and nothing else.

### Build target: `find_transform_instances`

`find_transform_instances(package)` walks a package and its sub-modules and returns `{"<module>_<index>": output alias}` for every transform output, including transforms generated into module-level lists. Use it in a transform module that takes them all as inputs:

```python
# myproject/datasets/schedule_build_target.py
from datetime import date

import polars as pl
from transforms.api import transform, incremental, Input, Output

from pipeline_smith.schedule import find_transform_instances
from myproject.datasets import clean, output

inputs = {}
for package in [clean, output]:
    inputs.update({name: Input(alias) for name, alias in find_transform_instances(package).items()})


@incremental(semantic_version=1, snapshot_inputs=[*inputs.keys()])
@transform.using(output_to=Output("/Project/datasets/schedule_build_target"), **inputs)
def compute(output_to, **inputs):
    output_to.write_table(pl.DataFrame({"date": [date.today()]}))
```

Pass the packages that hold the project's transforms, not the package that holds this file.

### Build input: `add_schedule_build_input`

`add_schedule_build_input(pipeline, alias)` goes in the project's `pipeline.py`, after discovery. It gives every transform on the pipeline (Spark and lightweight) the dataset at `alias` as an extra `Input` that its compute function never sees. Incremental transforms get it as a snapshot input, so a new transaction on it never forces a full recompute.

```python
# myproject/pipeline.py
from transforms.api import Pipeline
from pipeline_smith.schedule import add_schedule_build_input

from myproject import datasets

my_pipeline = Pipeline()
my_pipeline.discover_transforms(datasets)
add_schedule_build_input(my_pipeline, alias="/Project/datasets/schedule_build_input")
```

`alias` is an absolute Compass path or a dataset rid. The dataset is created by hand and needs one committed transaction.

### Schedule

Create a schedule with `schedule_build_input` as the input and `schedule_build_target` as the target, scoped as a connection build.

---

## 3. Writing datasets with a target file size

`pipeline_smith.write_dataset.write_spark_dataframe_repartitioned` writes a Spark DataFrame to a transform output with roughly `rows_per_file` rows per file, avoiding both many tiny files and a few oversized ones. Pass `partition_columns` to partition the output; other keyword arguments go to `write_dataframe`.

```python
from pipeline_smith.write_dataset import write_spark_dataframe_repartitioned

write_spark_dataframe_repartitioned(output_to=output, df=df, rows_per_file=500_000)
```

`rows_per_file` can be derived manually once, or automatically from the previous build's file sizes.
