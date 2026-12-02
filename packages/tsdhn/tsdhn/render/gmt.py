"""The one place that imports pygmt.

pygmt opens its GMT session at import time. By default GMT keeps session files
under `~/.gmt/sessions` with a `.ps-` suffix, and the AppArmor profile for
Ghostscript on Ubuntu 26.04 denies reads there, so every PDF export fails. The
profile allows the user's temporary directory, and GMT ignores
`GMT_SESSIONDIR` unless the directory already exists, so this module creates
one there before the import. A `GMT_SESSIONDIR` set by the caller wins.
"""

import os
import tempfile
from pathlib import Path


def _session_dir() -> Path:
    return Path(tempfile.gettempdir()) / f"tsdhn-gmt-{os.getuid()}"


if "GMT_SESSIONDIR" not in os.environ:
    _session_dir().mkdir(mode=0o700, exist_ok=True)
    os.environ["GMT_SESSIONDIR"] = str(_session_dir())

import pygmt  # noqa: E402
from pygmt.enums import GridRegistration, GridType  # noqa: E402
from pygmt.helpers import GMTTempFile  # noqa: E402

__all__ = ["GMTTempFile", "GridRegistration", "GridType", "pygmt"]
