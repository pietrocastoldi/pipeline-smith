import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import llm_stubs  # noqa: F401 — triggers sys.modules patching
