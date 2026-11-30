"""
Scope a Foundry schedule to one project with a connection build.

A connection build needs a build input upstream of every transform in the
project and a build target downstream of every one:

    find_transform_instances(package) -> {"<module>_<index>": output alias}
        every transform output in a package, to feed a schedule_build_target
        transform that takes them all as inputs.
    add_schedule_build_input(pipeline, alias) -> None
        gives every transform on a discovered Pipeline a hand-made dataset as
        an extra Input its compute function never sees; usage in its docstring.
"""

from pipeline_smith.schedule.build_input import add_schedule_build_input
from pipeline_smith.schedule.find_transforms import find_transform_instances

__all__ = ["add_schedule_build_input", "find_transform_instances"]
