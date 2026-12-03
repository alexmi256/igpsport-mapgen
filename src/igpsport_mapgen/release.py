"""Deciding whether a scheduled build has anything new to publish."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable

FORMATS = ('%a, %d %b %Y %H:%M:%S %Z', '%a, %d %b %Y %H:%M:%S GMT')


def parse_last_modified(value: str | None, *, now: dt.datetime | None = None) -> str:
    """Turn an HTTP Last-Modified header into the YYMMDD used in filenames.

    Geofabrik rebuilds ``-latest`` daily but publishes new OSM data less often, so
    this date is what decides whether a build is worth running: if a release for
    the same date exists, the artefacts would be identical.
    """
    if value:
        for fmt in FORMATS:
            try:
                return dt.datetime.strptime(value, fmt).strftime('%y%m%d')
            except ValueError:
                continue
    moment = now or dt.datetime.now(tz=dt.UTC)
    return moment.strftime('%y%m%d')


def release_tag(area: str, date: str) -> str:
    """Tag naming one published map: ``map-<area>-<YYMMDD>``."""
    return f'map-{area}-{date}'


def should_build(
    area: str,
    date: str,
    existing_tags: Iterable[str],
    *,
    force: bool = False,
) -> bool:
    """False when this area has already been published for the same source date."""
    if force:
        return True
    return release_tag(area, date) not in set(existing_tags)
