"""The OPL escaping rules, which a build in CI caught the hard way.

A tag value containing a literal ``%`` broke the build at the PBF conversion step, eleven
minutes in, with "not a hex char on line 1162837". The encoder had written ``%25`` instead of
``%25%`` — the escaping form without its trailing percent. These tests pin the whole set.
"""

from __future__ import annotations

import pytest

from igpsport_mapgen.opl import OplError, decode_tags, encode_tags, escape_value, unescape_value


@pytest.mark.parametrize(
    ('text', 'encoded'),
    [
        ('bike parking', 'bike%20%parking'),
        ('100%', '100%25%'),
        ('a,b', 'a%2C%b'),
        ('a=b', 'a%3D%b'),
        ('a@b', 'a%40%b'),
        ('line\nbreak', 'line%0A%break'),
        ('tab\there', 'tab%09%here'),
    ],
)
def test_escapes_match_the_opl_spec(text: str, encoded: str) -> None:
    assert escape_value(text) == encoded
    assert unescape_value(encoded) == text


def test_escapes_always_close_with_a_percent() -> None:
    """The bug: a trailing-percent-less escape is unparseable downstream."""
    for char in ' %,=@\n\t':
        assert escape_value(char).endswith('%')
        assert escape_value(char).count('%') == 2


def test_plain_text_is_left_alone() -> None:
    assert escape_value('Stationnement-pour-velos_1:2') == 'Stationnement-pour-velos_1:2'


def test_non_ascii_is_written_raw() -> None:
    assert escape_value('vélos') == 'vélos'


def test_printable_unicode_stays_raw_even_above_255() -> None:
    """Only the reserved characters and controls are escaped; an en dash is not."""
    assert escape_value('\u2013') == '\u2013'
    assert unescape_value('%2013%') == '\u2013'


def test_roundtrip_of_awkward_values() -> None:
    values = ['100% concrete', 'a,b=c@d', '50 % off', 'naïve café', '\u2013 dash', 'x%20%y']
    for value in values:
        assert unescape_value(escape_value(value)) == value


def test_trailing_percent_roundtrips() -> None:
    assert unescape_value(escape_value('100%')) == '100%'


def test_dangling_percent_is_rejected() -> None:
    with pytest.raises(OplError, match='dangling percent'):
        unescape_value('not%20an%escape')


def test_escaped_comma_does_not_split_a_tag() -> None:
    tags = {'name': 'Ein, zwei'}
    token = 'T' + encode_tags(tags)
    assert token.count(',') == 0
    assert decode_tags(token) == tags


def test_escaped_equals_does_not_split_a_tag() -> None:
    tags = {'name': 'x=y'}
    assert decode_tags('T' + encode_tags(tags)) == tags


def test_keys_are_escaped_too() -> None:
    tags = {'weird key': 'v'}
    token = 'T' + encode_tags(tags)
    assert ' ' not in token
    assert decode_tags(token) == tags


def test_tags_are_sorted_for_stable_output() -> None:
    assert encode_tags({'b': '2', 'a': '1'}) == 'a=1,b=2'
