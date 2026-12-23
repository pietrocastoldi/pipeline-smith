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

---

## 4. Dataset schemas

Define dataset schemas once, in YAML, and turn them into framework types (PySpark and Polars), checks and column descriptions.

The definitions have two independent parts:

- `fields/` holds the shared fields, in as many files as you like, organised however suits the project.
- `schemas/` describes the datasets: one file per dataset, listing its columns. A column points to a shared field with `ref`, or is defined inline when only that dataset has it.

How to split `fields/` is up to you: a single `common.yaml` works, and so does one file per source system or business concept, independent of the datasets. The example below takes the second approach, with a customer file and an ERP file. Either way, a field can appear in many datasets while its type and description are written once.

```yaml
# definitions/fields/customer.yaml
customer_id:
  type: string
  nullable: false

customer_tier:
  type: string
  accepted_values: [FREE, PRO]  # optional closed list
```

```yaml
# definitions/fields/erp.yaml
erp_document_number:
  type: string
  description: "Document number in the ERP"

erp_company_code:
  type: string
  description: "Company that owns the document in the ERP"
```

```yaml
# definitions/schemas/orders.yaml
description: "Order events"
primary_key: [customer_id]   # optional, must name fields of the schema
fields:
  - ref: customer_id           # from fields/customer.yaml
  - ref: customer_tier
  - ref: erp_document_number   # from fields/erp.yaml
  - name: amount               # inline, only this dataset has it
    type: double
  - name: ordered_at
    type: timestamp<Europe/Rome>   # `timestamp` alone has no time zone
```

```python
from pipeline_smith.schema import load
from pipeline_smith.schema.adapters import polars, pyspark

store = load(base_path="definitions")
schema = store.orders                            # store.americas.orders for schemas/americas/orders.yaml
struct_type = pyspark.to_schema(schema=schema)   # pyspark.sql.types.StructType
polars_schema = polars.to_schema(schema=schema)  # polars.Schema; map<K,V> becomes list<struct<key,value>>

# Foundry schema check: Polars types on single-node transforms, Spark types on Spark transforms
E.schema().equals(polars.to_column_types(schema=schema))   # {column name: Polars data type}
E.schema().equals(pyspark.to_column_types(schema=schema))  # {column name: Spark DataType}

# Accepted values as a StrEnum for code
CustomerTier = schema.customer_tier.enum                     # CustomerTier.PRO == "PRO"

# Column descriptions for the written dataset
output.write_dataframe(df=df, column_descriptions=schema.column_descriptions())
```

Invalid definitions raise `pipeline_smith.schema.LoadError` at load time, naming the file.

### Reference

#### Layout

```
definitions/
├── fields/              shared fields, any number of files, split as you prefer
│   ├── customer.yaml
│   └── erp.yaml
└── schemas/             one file per dataset
    ├── orders.yaml          -> store.orders
    └── clean/
        └── invoices.yaml    -> store.clean.invoices
```

- File names and sub-folders under `fields/` are only for organisation. All files load into one flat catalog, so a `ref` is the field name alone (`ref: customer_id`, not `customer.customer_id`), and a field name defined in two files is an error.
- Sub-folders of `schemas/` become namespaces on the store.
- `fields/` is optional: a schema can define every column inline.

#### Field properties

| Property | Default | Meaning |
|---|---|---|
| `type` | required | See Types. |
| `description` | `""` | Column description; `schema.column_descriptions()` returns every field, `""` where none is set, so stale descriptions are cleared on write. |
| `nullable` | `true` | `false` reaches the Spark schema; Polars schemas have no nullability. |
| `accepted_values` | none | Closed list of non-null string values. Nulls are governed by `nullable`, not listed here. Exposed as `field.accepted_values` (tuple, ending with `None` when the field is nullable, ready for `is_in`) and `field.enum` (a `StrEnum` named after the field: `principal_type` -> `PrincipalType`, `"live"` -> `LIVE`). |

A field is also a `str` equal to its name (str equality and hash), so `pl.col(schema.order_id)`, `F.col(schema.order_id)` and `df.select(*schema.fields)` work without `.name`; `str(field)` is the bare name and `repr` shows all properties.

A schema entry is either `ref: <shared field>` or an inline field with `name` and the properties above. A `ref` can override `name`, `type`, `description`, `nullable` and `accepted_values` for that schema.

#### Schema properties

| Property | Default | Meaning |
|---|---|---|
| `description` | `""` | Dataset description. |
| `primary_key` | none | List of column names; each must be a field of the schema. |
| `fields` | required | The columns, in order. |

#### Types

| YAML | Spark | Polars |
|---|---|---|
| `string`, `boolean`, `binary`, `date` | `StringType`, `BooleanType`, `BinaryType`, `DateType` | `String`, `Boolean`, `Binary`, `Date` |
| `int`, `long`, `float`, `double` | `IntegerType`, `LongType`, `FloatType`, `DoubleType` | `Int32`, `Int64`, `Float32`, `Float64` |
| `timestamp` | `TimestampType` | `Datetime("us")`, no time zone |
| `timestamp<zone>` (`timestamp<UTC>`, `timestamp<Europe/Rome>`) | `TimestampType` | `Datetime("us", zone)` |
| `array<T>` | `ArrayType` | `List` |
| `map<K,V>` | `MapType` | `List(Struct(key, value))`, Polars has no map type |
| `struct<name:T,...>` | `StructType` | `Struct` |

No unsigned integer types.

#### Checks

Building checks stays in the transform; the schema supplies what they need: `to_column_types` for `E.schema().equals`, `primary_key` for `E.primary_key` or `E.group_by(...).is_unique()`, `nullable` for `E.col(...).non_null()`, `accepted_values` for `E.col(...).is_in(...)`.

Loop over `schema.fields` so a field gains its check from the YAML alone, without touching the transform:

```python
from transforms.api import Check
from transforms import expectations as E

output_checks = [
    Check(
        expectation=E.schema().equals(polars.to_column_types(schema=schema)),
        name="Schema matches expected",
        on_error="FAIL",
    ),
    Check(
        expectation=E.primary_key(*schema.primary_key),
        name=f"{', '.join(schema.primary_key)} is primary key",
        on_error="FAIL",
    ),
    *[
        Check(
            expectation=E.col(schema_field.name).non_null(),
            name=f"{schema_field.name} is never null",
            on_error="FAIL",
        )
        for schema_field in schema.fields
        if not schema_field.nullable
    ],
    *[
        Check(
            expectation=E.col(schema_field.name).is_in(*schema_field.accepted_values),
            name=f"{schema_field.name} is an accepted value",
            on_error="FAIL",
        )
        for schema_field in schema.fields
        if schema_field.accepted_values
    ],
]
```

- Foundry's `is_in` fails on null rows unless `None` is in the list; `accepted_values` already ends with `None` when the field is nullable.
- Pass `accepted_values`, not enum members, to `is_in`: Polars casts a list of `StrEnum` members to its Enum dtype and raises on any value outside it, the exact case a check must report.
