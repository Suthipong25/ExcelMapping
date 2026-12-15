"""Vercel entry: every /api/* request is rewritten here (see vercel.json)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import Handler  # noqa: E402


class handler(Handler):  # Vercel's Python runtime looks for a top-level class named `handler`
    pass
