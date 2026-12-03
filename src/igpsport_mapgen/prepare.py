"""The prepare pass: drop unwanted ways, name unnamed POIs, remap classes.

Runs over OPL with constant memory, so it scales from a city block to a
province. Everything it does is decided by :class:`igpsport_mapgen.rules.Rules`,
which makes it testable without any map data.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .opl import OplRecord, iter_records
from .rules import Rules


@dataclass
class PrepareStats:
    """What the pass did, for the build log."""

    written: int = 0
    dropped: int = 0
    named: int = 0
    remapped: int = 0
    dropped_by_rule: Counter[str] = field(default_factory=Counter)

    def summary(self) -> str:
        rules = '; '.join(f'{rule} x{count}' for rule, count in sorted(self.dropped_by_rule.items())) or 'none'
        return f'dropped {self.dropped} [{rules}], named {self.named} POIs, remapped {self.remapped}'


def _rule_label(rule: dict[str, str]) -> str:
    return '&'.join(f'{key}={value}' for key, value in sorted(rule.items()))


def prepare_record(record: OplRecord, rules: Rules, stats: PrepareStats) -> str | None:
    """Apply the rules to one record and return the line to write, or None to drop it."""
    if record.kind == 'w':
        reason = rules.drop_reason(record.tags)
        if reason is not None:
            stats.dropped += 1
            stats.dropped_by_rule[_rule_label(reason)] += 1
            return None
        changed = False
        for remap in rules.remap:
            if remap.applies(record.tags):
                record.tags[remap.key] = remap.new_value
                stats.remapped += 1
                changed = True
                break
        stats.written += 1
        return record.render() if changed else record.raw

    if record.kind == 'n' and 'name' not in record.tags:
        for (key, value), label in rules.name_pois.items():
            if record.tags.get(key) == value:
                record.tags['name'] = label
                stats.named += 1
                break
        if 'name' in record.tags:
            stats.written += 1
            return record.render()

    stats.written += 1
    return record.raw


def run(in_path: Path, out_path: Path, rules: Rules) -> PrepareStats:
    """Rewrite `in_path` into `out_path`, returning what changed."""
    stats = PrepareStats()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open('w', encoding='utf-8') as handle:
        for record in iter_records(str(in_path)):
            line = prepare_record(record, rules, stats)
            if line is not None:
                handle.write(line)
    return stats
