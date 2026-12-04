"""Runtime configuration helpers with Coneale-first, legacy-compatible names."""

from __future__ import annotations

import os
from collections.abc import Mapping

LEGACY_DEFAULT_API_URL = "https://api.hermes.bchbenjamin.in"


def api_base_url(environ: Mapping[str, str] | None = None) -> str:
    """Resolve the Coneale API URL while preserving PAI_API_URL deployments."""
    env = os.environ if environ is None else environ
    value = env.get("CONEALE_API_URL") or env.get("PAI_API_URL") or LEGACY_DEFAULT_API_URL
    return value.rstrip("/")
