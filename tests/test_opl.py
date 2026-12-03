"""OPL parsing and rewriting, including the escaping trap."""

from __future__ import annotations

from pathlib import Path

import pytest

from igpsport_mapgen.opl import (
    OplError,
    decode_tags,
    encode_tags,
    escape_value,
    iter_records,
    parse_record,
    unescape_value,
)

NODE_LINE = 'n1234 v1 dV c0 t2024-01-01T00:00:00Z i0 u Tamenity=bicycle_parking x-73.5674 y45.5019\n'
WAY_LINE = 'w999 v3 dV c0 t2024-01-01T00:00:00Z i0 u Thighway=service,service=alley Nn1,n2,n3\n'


def test_parse_node() -> None:
    record = parse_record(NODE_LINE)
    assert record is not None
    assert record.kind == 'n'
    assert record.object_id == 1234
    assert record.tags == {'amenity': 'bicycle_parking'}
    assert record.refs == []


def test_parse_way_refs_strip_the_n_prefix() -> None:
    record = parse_record(WAY_LINE)
    assert record is not None
    assert record.refs == [1, 2, 3]
    assert record.tags == {'highway': 'service', 'service': 'alley'}


def test_parse_ignores_non_objects() -> None:
    assert parse_record('\n') is None
    assert parse_record('# a comment\n') is None


def test_parse_rejects_bad_id() -> None:
    with pytest.raises(OplError, match='bad object id'):
        parse_record('wXYZ v1\n')


def test_render_without_change_preserves_the_line() -> None:
    record = parse_record(WAY_LINE)
    assert record is not None
    assert record.render().strip() == WAY_LINE.strip()


def test_render_reflects_tag_changes() -> None:
    record = parse_record(WAY_LINE)
    assert record is not None
    record.tags['highway'] = 'pedestrian'
    rendered = record.render()
    assert 'highway=pedestrian' in rendered
    assert 'service=alley' in rendered


def test_space_escapes_to_percent20percent() -> None:
    """This osmium writes a space as %20%, and rejects a plain %20 escape."""
    assert escape_value('bike parking') == 'bike%20%parking'
    assert unescape_value('bike%20%parking') == 'bike parking'


def test_escape_roundtrip_with_accents() -> None:
    text = 'Stationnement pour vélos'
    assert unescape_value(escape_value(text)) == text


def test_encode_tags_is_sorted_and_decodable() -> None:
    token = 'T' + encode_tags({'highway': 'service', 'service': 'alley'})
    assert token == 'Thighway=service,service=alley'
    assert decode_tags(token) == {'highway': 'service', 'service': 'alley'}


def test_iter_records_streams_a_file(tmp_path: Path) -> None:
    path = tmp_path / 'sample.opl'
    path.write_text(NODE_LINE + WAY_LINE, encoding='utf-8')
    records = list(iter_records(str(path)))
    assert [record.kind for record in records] == ['n', 'w']
