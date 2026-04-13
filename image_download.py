from __future__ import annotations

import base64
import tempfile
from pathlib import Path
from typing import Any


async def download_image_as_base64_via_save(
    image: Any,
    cookies=None,
    *,
    logger=None,
) -> str | None:
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            saved_path = await image.save(path=tmpdir, cookies=cookies, verbose=False)
            if not saved_path:
                return None
            return base64.b64encode(Path(saved_path).read_bytes()).decode("utf-8")
    except Exception as exc:
        if logger is not None:
            logger.error(f"Error downloading image: {exc}")
        return None
