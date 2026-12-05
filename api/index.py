"""Vercel serverless entry point for the EcoLoop API.

Vercel runs files in the top-level ``api/`` directory as Python functions.
``vercel.json`` rewrites every ``/api/*`` request here, and FastAPI routes it
using the original path. The application code lives in ``backend/app``.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.main import app  # noqa: E402

__all__ = ["app"]
