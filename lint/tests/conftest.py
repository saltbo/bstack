"""Tests build throwaway repositories, so the git variables a hook sets must not point them at this one."""

import os

for name in [n for n in os.environ if n.startswith("GIT_")]:
    del os.environ[name]
