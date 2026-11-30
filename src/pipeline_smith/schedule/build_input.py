import functools

from transforms.api import Pipeline, Input
from transforms.api._incremental import _IncrementalCompute


def add_schedule_build_input(pipeline: Pipeline, alias: str) -> None:
    """Give every transform on *pipeline* the schedule build input as an Input its compute function never sees.

    *alias* is what ``transforms.api.Input`` takes: an absolute Compass path or a dataset rid. With
    that dataset upstream of every transform, a schedule from it to the project's build target is a
    connection build over the project and nothing else. Incremental transforms get it as a snapshot
    input, so a new transaction on it never forces a full recompute.

    Usage, in the project's ``pipeline.py`` after discovery::

        from transforms.api import Pipeline
        from pipeline_smith.schedule import add_schedule_build_input

        from myproject import datasets

        my_pipeline = Pipeline()
        my_pipeline.discover_transforms(datasets)
        add_schedule_build_input(my_pipeline, alias="/Project/datasets/schedule_build_input")

    The dataset is created by hand and needs one committed transaction.
    """
    # Lightweight transforms.
    for container_transform in pipeline.container_transforms_configurations:
        container_transform._transform.inputs["schedule_build_input"] = Input(alias)
        container_transform._transform.parameters["schedule_build_input"] = (
            container_transform._transform.inputs["schedule_build_input"]
        )
        # Keep incremental transforms incremental: the new input is a snapshot input.
        if container_transform._incremental.is_incremental:
            object.__setattr__(
                container_transform._incremental,
                "snapshot_inputs",
                [*(container_transform._incremental.snapshot_inputs or []), "schedule_build_input"],
            )

    # Spark transforms.
    for transform in pipeline.transforms:
        transform.inputs["schedule_build_input"] = Input(alias)
        transform.parameters["schedule_build_input"] = transform.inputs["schedule_build_input"]
        # Keep incremental transforms incremental: the new input is a snapshot input.
        if isinstance(transform.compute, _IncrementalCompute):
            transform.compute._snapshot_inputs.append("schedule_build_input")
        # Checks: Transform.validate requires every input to be a parameter of the compute
        # function, so the name is appended to the recorded argspec.
        transform._argspec = transform._argspec._replace(args=[*transform._argspec.args, "schedule_build_input"])
        # Runtime: Foundry calls the compute function with every input as a keyword argument, so a
        # wrapper drops this one first.
        compute_func = transform._compute_func

        @functools.wraps(compute_func)
        def compute_without_schedule_build_input(*args, compute_func=compute_func, **kwargs):  # bound per iteration
            kwargs.pop("schedule_build_input")
            return compute_func(*args, **kwargs)

        transform._compute_func = compute_without_schedule_build_input
