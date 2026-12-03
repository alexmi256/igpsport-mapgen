"""Reading and rewriting OSM OPL.

OPL keeps one object per line, which is what makes the whole pipeline streaming:
the Quebec 150 km extract is 2.3 GB of text and never has to be held in memory
to rewrite tags or drop ways.

Two quirks of this format matter and are handled here rather than by callers:

* tag values are percent-escaped as ``%hex%`` for space, ``%``, ``,``, ``=``, ``@``
  and control characters (osmium's own output reads
  ``Stationnement%20%pour%20%v%C3%A9los``); a hand-written ``name=bike parking``
  is rejected outright, and an unescaped ``%`` makes the file unparseable;
* node references carry an ``n`` prefix on every element of the ``N`` token.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

#: Characters that must be escaped plus the control range, per the OPL spec.
_ESCAPED_CHARS = frozenset(' %,=@')
_HEX_ESCAPE = re.compile(r'%([0-9A-Fa-f]{1,6})%')
_REF = re.compile(r'n(\d+)')


class OplError(RuntimeError):
    """Raised when a line does not look like OPL."""


@dataclass
class OplRecord:
    """One OSM object parsed out of an OPL line."""

    kind: str
    """'n', 'w' or 'r'."""

    object_id: int
    tokens: list[str]
    tags: dict[str, str] = field(default_factory=dict)
    tag_index: int = -1
    """Index of the ``T`` token inside `tokens`, or -1 when the object has no tags."""

    refs: list[int] = field(default_factory=list)
    """Node ids for ways: the ``N`` token, with the `n` prefixes stripped."""

    raw: str = ''

    def render(self) -> str:
        """Serialise the record, re-encoding the tag token from `tags`."""
        if self.tag_index >= 0:
            self.tokens[self.tag_index] = 'T' + encode_tags(self.tags)
        return ' '.join(self.tokens) + '\n'


def escape_value(value: str) -> str:
    """Encode text the way osmium's OPL writer does.

    Every escape is ``%hex%`` with the trailing percent - the form without it
    (``%25``) is what a hand-rolled encoder produces, and osmium then fails with
    "not a hex char" thousands of lines later.
    """
    out: list[str] = []
    for char in value:
        code = ord(char)
        if char in _ESCAPED_CHARS or code < 0x20 or code == 0x7F:
            width = 2 if code < 0x100 else 4
            out.append(f'%{code:0{width}X}%')
        else:
            out.append(char)
    return ''.join(out)


def unescape_value(value: str) -> str:
    """Decode ``%hex%`` escapes, refusing input a dangling ``%`` would corrupt."""
    if '%' not in value:
        return value
    stripped = _HEX_ESCAPE.sub('', value)
    if '%' in stripped:
        msg = f'dangling percent escape in {value!r}'
        raise OplError(msg)
    return _HEX_ESCAPE.sub(lambda match: chr(int(match.group(1), 16)), value)


def encode_tags(tags: dict[str, str]) -> str:
    return ','.join(f'{escape_value(key)}={escape_value(tags[key])}' for key in sorted(tags))


def decode_tags(token: str) -> dict[str, str]:
    tags: dict[str, str] = {}
    for pair in token[1:].split(','):
        if '=' in pair:
            key, value = pair.split('=', 1)
            tags[unescape_value(key)] = unescape_value(value)
    return tags


def parse_record(line: str) -> OplRecord | None:
    """Parse one OPL line. Returns None for lines that are not OSM objects."""
    stripped = line.rstrip('\r\n')
    if not stripped:
        return None
    kind = stripped[0]
    if kind not in ('n', 'w', 'r'):
        return None
    tokens = stripped.split(' ')
    try:
        object_id = int(tokens[0][1:])
    except ValueError as exc:
        raise OplError(f'bad object id in {stripped[:40]!r}') from exc

    record = OplRecord(kind=kind, object_id=object_id, tokens=tokens, raw=stripped + '\n')
    for index, token in enumerate(tokens):
        if token.startswith('T'):
            record.tag_index = index
            record.tags = decode_tags(token)
        elif token.startswith('N'):
            # Refs may carry inline locations (``n123x-73.5y45.5``) when osmium is
            # asked for --add-locations; only the leading digits are the id.
            record.refs = [int(match.group(1)) for match in _REF.finditer(token[1:])]
    return record


def iter_records(path: str) -> Iterator[OplRecord]:
    """Stream records, skipping any line that is not an OSM object."""
    with open(path, encoding='utf-8', errors='replace') as handle:
        for line in handle:
            record = parse_record(line)
            if record is not None:
                yield record


def remap_tag(record: OplRecord, key: str, old: str, new: str) -> bool:
    """Change one tag value in place. Returns True when something changed."""
    if record.tags.get(key) != old:
        return False
    record.tags[key] = new
    return True
