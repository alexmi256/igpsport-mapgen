"""Scheduling decisions: source dates, release tags, and skip logic."""

from __future__ import annotations

import datetime as dt

from igpsport_mapgen.release import parse_last_modified, release_tag, should_build


def test_parses_rfc1123_dates() -> None:
    assert parse_last_modified('Sat, 07 Nov 2026 05:06:51 GMT') == '261107'
    assert parse_last_modified('Sat, 07 Nov 2026 05:06:51 UTC') == '261107'


def test_unparseable_header_falls_back_to_today() -> None:
    now = dt.datetime(2026, 11, 8, 12, 0, tzinfo=dt.UTC)
    assert parse_last_modified(None, now=now) == '261108'
    assert parse_last_modified('yesterday', now=now) == '261108'


def test_release_tag_names_the_area_and_date() -> None:
    assert release_tag('montreal', '261107') == 'map-montreal-261107'


def test_skips_when_that_date_is_already_published() -> None:
    tags = ['map-montreal-261106', 'map-montreal-261107']
    assert should_build('montreal', '261107', tags) is False
    assert should_build('montreal', '261108', tags) is True


def test_force_overrides_the_skip() -> None:
    assert should_build('montreal', '261107', ['map-montreal-261107'], force=True) is True


def test_another_areas_release_does_not_block_this_one() -> None:
    assert should_build('montreal', '261107', ['map-lyon-261107']) is True
