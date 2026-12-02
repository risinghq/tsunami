"""Download an observation file once and keep it."""

import os
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

AGENT = "tsunami"
SCHEMES = {"https", "file"}


def fetch(url: str, path: Path, timeout: float = 60.0) -> Path:
    """Download url to path unless path exists, and return path.

    The file appears only when the download is whole, so an interrupted
    fetch leaves nothing a later run would mistake for data. A file: URL
    copies a local file, as for data fetched by hand.
    """
    if urllib.parse.urlsplit(url).scheme not in SCHEMES:
        raise ValueError(f"{url} is not an https or file URL")
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})  # noqa: S310
    descriptor, partial = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with (
            os.fdopen(descriptor, "wb") as out,
            urllib.request.urlopen(request, timeout=timeout) as response,  # noqa: S310
        ):
            while chunk := response.read(1 << 16):
                out.write(chunk)
        os.replace(partial, path)
    except BaseException:
        os.unlink(partial)
        raise
    return path
