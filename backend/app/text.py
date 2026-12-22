"""Small helpers for writing sentences."""

from collections.abc import Iterable
from datetime import date


def day(value: str | date) -> str:
    value = date.fromisoformat(value) if isinstance(value, str) else value
    return f"{value.day} {value:%b}"


def dates(first: str, last: str) -> str:
    return day(first) if first == last else f"{day(first)} to {day(last)}"


def units(number: float) -> str:
    return count(round(number), "unit")


def count(number: int, noun: str) -> str:
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def join(items: Iterable[str], last: str = "and") -> str:
    items = list(items)
    return f"{', '.join(items[:-1])} {last} {items[-1]}" if len(items) > 1 else "".join(items)
