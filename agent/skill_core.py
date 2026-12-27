"""Makes the packaged skill's core importable, so the app and the skill share one implementation."""
import os
import sys

from path_utils import get_bundle_dir

_SCRIPTS = os.path.join(get_bundle_dir(), "skill", "jstmyrb", "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from jstmyrb_core import ats, critic, document, exports, layout, matching, planner, text, vault, webpage  # noqa: E402,F401
