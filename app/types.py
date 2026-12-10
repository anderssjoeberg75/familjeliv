"""Shared field types. Text is trimmed before its length is checked, so "   " is too short."""
from typing import Annotated

from pydantic import StringConstraints


def Text(max_length: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]
