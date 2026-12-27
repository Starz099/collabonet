"""Turn what the language model returned into filters a search page accepts.

Pure functions: no database, no network. The model is not trusted. Every name must be a field the search offers, every
list value must be one of the allowed values, numbers must be in range, and the result must pass the search's own
validation model. Anything else is dropped and reported as unmatched. The caller decides what to do with the report.
"""
import json
import math
import re
from dataclasses import dataclass, field, replace
from datetime import date

from pydantic import ValidationError

KINDS = ("list", "int", "number", "bool", "choice", "date")


@dataclass(frozen=True)
class Field:
    """One filter the model may set.

    name    the search's parameter name
    kind    list (several allowed values), choice (one allowed value), int, number, bool or date (YYYY-MM-DD)
    help    one line telling the model what the filter means
    source  key of the option list read from the database for a list or choice filter
    options (value, label) pairs; filled from `source` for each request, or fixed in the definition
    group   the search's filter id, used to mark a filter as ranking-only
    needs   permission tier the viewer must hold ("advanced" or "rates"), or "" for none
    low, high  inclusive limits of a number
    """
    name: str
    kind: str
    help: str
    group: str
    source: str = ""
    options: tuple = ()
    needs: str = ""
    low: float | None = None
    high: float | None = None


@dataclass
class Result:
    filters: dict = field(default_factory=dict)
    groups: list = field(default_factory=list)      # search filter ids of the kept filters, in field order
    unmatched: list = field(default_factory=list)   # values and filters that were dropped


def with_options(fields, lists):
    """The fields that can be used: list and choice filters need at least one allowed value."""
    out = []
    for f in fields:
        if f.kind in ("list", "choice"):
            options = f.options or tuple(lists.get(f.source) or ())
            if not options:
                continue
            f = replace(f, options=tuple(options))
        out.append(f)
    return tuple(out)


def _lookup(options):
    table = {}
    for value, label in options:
        table.setdefault(str(value).strip().lower(), value)
        table.setdefault(str(label).strip().lower(), value)
    return table


def _number(value, low, high, whole):
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        if not re.fullmatch(r"-?\d+(\.\d+)?", text):
            return None
        value = float(text)
    if not isinstance(value, int | float) or not math.isfinite(value):
        return None
    if (low is not None and value < low) or (high is not None and value > high):
        return None
    return round(value) if whole else (int(value) if float(value).is_integer() else round(float(value), 2))


def coerce(f, value):
    """(kept value or None, dropped list). A filter with nothing valid left is None."""
    if f.kind == "list":
        items = value if isinstance(value, list) else [value]
        table = _lookup(f.options)
        kept, dropped = [], []
        for item in items:
            if isinstance(item, str | int | float) and not isinstance(item, bool) and str(item).strip():
                hit = table.get(str(item).strip().lower())
                if hit is None:
                    dropped.append(str(item))
                elif hit not in kept:
                    kept.append(hit)
            elif item not in (None, ""):
                dropped.append(str(item))
        return (kept or None), dropped
    if f.kind == "choice":
        hit = _lookup(f.options).get(str(value).strip().lower()) if isinstance(value, str) else None
        return hit, ([] if hit is not None else [str(value)])
    if f.kind in ("int", "number"):
        got = _number(value, f.low, f.high, f.kind == "int")
        return got, ([] if got is not None else [str(value)])
    if f.kind == "bool":
        return (True if value is True or (isinstance(value, str) and value.strip().lower() == "true") else None), []
    if f.kind == "date":
        try:
            return (date.fromisoformat(value.strip()).isoformat() if isinstance(value, str) else None), []
        except ValueError:
            return None, [str(value)]
    return None, []


def _drop_failed(data, error):
    """Remove the fields a validation error names. Returns False when it names none that are left."""
    names = {e["loc"][0] for e in error.errors() if e["loc"]}
    gone = [n for n in names if n in data]
    for n in gone:
        del data[n]
    return bool(gone)


def sanitize(raw, fields, *, can, pairs, model, base=None):
    """Keep only what the search can run. `raw` is the model's `filters` value (anything), `fields` the usable fields,
    `can` the permission tiers the viewer holds, `pairs` (low, high) names whose order must hold, `model` the pydantic
    class the search validates with and `base` values the page fixes (for example the kind of Find Work item)."""
    result = Result()
    raw = raw if isinstance(raw, dict) else {}
    by_name = {f.name: f for f in fields}
    for name in raw:
        if name not in by_name:
            result.unmatched.append(str(name))
    data = {}
    for f in fields:
        if f.name not in raw or raw[f.name] in (None, "", []):
            continue
        if f.needs and not can.get(f.needs):
            result.unmatched.append(f.name)
            continue
        kept, dropped = coerce(f, raw[f.name])
        result.unmatched += dropped
        if kept is not None:
            data[f.name] = kept
    for low, high in pairs:
        if low in data and high in data and data[low] > data[high]:
            result.unmatched += [low, high]
            del data[low], data[high]
    for _ in range(len(data) + 1):
        try:
            model.model_validate({**(base or {}), **data})
            break
        except ValidationError as error:
            if not _drop_failed(data, error):
                data = {}
                break
    else:
        data = {}
    result.filters = {f.name: data[f.name] for f in fields if f.name in data}
    for f in fields:
        if f.name in data and f.group not in result.groups:
            result.groups.append(f.group)
    return result


_JSON = re.compile(r"\{.*\}", re.S)


def parse_reply(text):
    """The JSON object in the model's reply. Models sometimes wrap it in a code fence or add a sentence around it.
    Returns None when there is no object."""
    if not isinstance(text, str):
        return None
    found = _JSON.search(text)
    for candidate in (text, found.group(0) if found else None):
        if not candidate:
            continue
        try:
            value = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None
