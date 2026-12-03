"""Reading and rewriting OSM OPL.

OPL keeps one object per line, which is what makes the whole pipeline streaming:
the Quebec 150 km extract is 2.3 GB of text and never has to be held in memory
to rewrite tags or drop ways.

Two quirks of this format matter and are handled here rather than by callers:

* tag values are percent-escaped, and a literal space is written as ``%20%``
  (osmium's own output reads ``Stationnement%20%pour%20%v%C3%A9los``), so a
  hand-written ``name=bike parking`` is rejected outright;
* node references carry an ``n`` prefix on every element of the ``N`` token.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field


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
    """Encode a tag value the way this osmium version expects."""
    out = []
    for char in value:
        if char == ' ':
            out.append('%20%')
        elif char.isalnum() or char in '-_.:/':
            out.append(char)
        else:
            out.append(f'%{ord(char):02X}')
    return ''.join(out)


def unescape_value(value: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(value):
        char = value[i]
        if char != '%':
            out.append(char)
            i += 1
            continue
        chunk = value[i + 1 : i + 3]
        if len(chunk) == 2 and all(c in '0123456789abcdefABCDEF' for c in chunk):
            out.append(chr(int(chunk, 16)))
            i += 3
        else:
            i += 1
    return ''.join(out)


def encode_tags(tags: dict[str, str]) -> str:
    return ','.join(f'{key}={escape_value(tags[key])}' for key in sorted(tags))


def decode_tags(token: str) -> dict[str, str]:
    tags: dict[str, str] = {}
    for pair in token[1:].split(','):
        if '=' in pair:
            key, value = pair.split('=', 1)
            tags[key] = unescape_value(value)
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
            record.refs = [int(ref[1:]) if ref.startswith('n') else int(ref) for ref in token[1:].split(',') if ref]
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
