"""Tag matching rules: what to drop, what to spare, what to rename."""

from __future__ import annotations

from dataclasses import dataclass, field

PREFIX = '*'

BIKE_HIGHWAYS = frozenset({'cycleway'})
BIKE_VALUES = frozenset({'yes', 'designated', 'official', 'permissive'})


def value_matches(actual: str | None, wanted: str) -> bool:
    """Compare a tag value, honouring a trailing ``*`` as a prefix match.

    Prefix matching is what makes ``surface=concrete*`` cover ``concrete``,
    ``concrete:plates`` and ``concrete:lanes`` without enumerating subtypes.
    """
    if actual is None:
        return False
    if wanted.endswith(PREFIX):
        return actual.startswith(wanted[: -len(PREFIX)])
    return actual == wanted


def tags_match(tags: dict[str, str], wanted: dict[str, str]) -> bool:
    """True when every pair in `wanted` matches (AND semantics)."""
    return all(value_matches(tags.get(key), value) for key, value in wanted.items())


def has_bike_tags(tags: dict[str, str]) -> bool:
    """True when the way carries any sign of bike access.

    Exclusions ask "is this a footway I do not want?"; a way that also grants
    bike access answers no. Fourteen cycleways in Montreal are dual-tagged
    ``highway=footway`` + ``footway=sidewalk`` and were deleted before this
    guard existed.
    """
    if tags.get('highway') in BIKE_HIGHWAYS:
        return True
    if tags.get('bicycle') in BIKE_VALUES or tags.get('bicycle_road') in BIKE_VALUES:
        return True
    return any(key.startswith('cycleway') for key in tags)


@dataclass(frozen=True)
class Remap:
    """Change one tag value when the object also carries `when`."""

    key: str
    value: str
    new_value: str
    when: dict[str, str] = field(default_factory=dict)

    def applies(self, tags: dict[str, str]) -> bool:
        return tags.get(self.key) == self.value and tags_match(tags, self.when)


@dataclass(frozen=True)
class Rules:
    """Everything the prepare pass does, as data."""

    exclude: tuple[dict[str, str], ...] = ()
    remap: tuple[Remap, ...] = ()
    name_pois: dict[tuple[str, str], str] = field(default_factory=dict)
    protect: tuple[str, ...] = ('cycleway', 'path')

    def drop_reason(self, tags: dict[str, str]) -> dict[str, str] | None:
        """Return the matching exclusion rule, or None to keep the object."""
        if has_bike_tags(tags):
            return None
        for rule in self.exclude:
            if tags_match(tags, rule):
                return rule
        return None
