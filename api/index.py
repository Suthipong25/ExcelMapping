"""Vercel entry: every /api/* request is rewritten here (see vercel.json)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import Handler as handler  # noqa: E402  Vercel looks for a class named `handler`
