"""End-to-end build: source extract to installable .map files."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import build, prepare, thin
from .areas import Area
from .measure import HARD_LIMIT, TileLoad, over_budget, score, summarise

PACKAGE_ROOT = Path(__file__).resolve().parent
PROFILE_MAIN = PACKAGE_ROOT / 'profiles' / 'tag-binavi-bike.xml'
PROFILE_OVERVIEW = PACKAGE_ROOT / 'profiles' / 'tag-binavi-overview.xml'


class BudgetError(RuntimeError):
    """Raised when a built map still holds tiles past the measured device ceiling."""


@dataclass
class BuildResult:
    """What a build produced, for logs, tests and the release notes."""

    map_path: Path
    overview_path: Path | None
    tiles: list[TileLoad] = field(default_factory=list)
    tiles_before_thin: list[TileLoad] = field(default_factory=list)
    dropped_ways: int = 0
    prepare_summary: str = ''
    budget: float = 0.0
    tiles_over_budget: int = 0
    """Over the area's target weight - reported, not fatal."""
    tiles_over_limit: int = 0
    """Over the measured device ceiling - fatal unless explicitly allowed."""

    @property
    def worst_score(self) -> float:
        if not self.tiles:
            return 0.0
        return max(score(tile.records, tile.points) for tile in self.tiles)

    def summary(self) -> str:
        lines = [
            f'map: {self.map_path.name}',
            f'before thinning: {summarise(self.tiles_before_thin)}',
            f'after thinning:  {summarise(self.tiles)}',
            f'worst weighted score: {self.worst_score:.0f} (target {self.budget:.0f}, device limit {HARD_LIMIT:.0f})',
            f'tiles over target: {self.tiles_over_budget}, over device limit: {self.tiles_over_limit}',
            f'prepare: {self.prepare_summary}',
        ]
        if self.overview_path is not None:
            lines.append(f'overview: {self.overview_path.name}')
        return '\n'.join(lines)


def build_area(
    area: Area,
    *,
    source_pbf: Path,
    workdir: Path,
    outdir: Path,
    date: str,
    classpath: str,
    tool_dir: Path,
    threads: int = 4,
    heap: str = '4g',
    budget: float | None = None,
    thin_enabled: bool = True,
    allow_over_budget: bool = False,
) -> BuildResult:
    """Build the main map (and overview) for one area.

    `date` is the source extract date and lands in the filename, so a user can
    always tell which OSM data they are looking at.
    """
    limit = budget if budget is not None else float(area.budget_records)
    # Absolute from here on: the dumper runs with cwd set to tools/, where relative
    # paths silently resolve to the wrong place.
    workdir = workdir.resolve()
    outdir = outdir.resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    outdir.mkdir(parents=True, exist_ok=True)

    clip = workdir / 'clip.pbf'
    clip_opl = workdir / 'clip.opl'
    prep_opl = workdir / 'prepared.opl'
    prep_pbf = workdir / 'prepared.pbf'
    first_map = workdir / 'main-unthinned.map'
    final_map = workdir / 'main.map'

    build.extract(source_pbf, area.bbox, clip)
    build.pbf_to_opl(clip, clip_opl)
    stats = prepare.run(clip_opl, prep_opl, area.rules)
    build.opl_to_pbf(prep_opl, prep_pbf)

    build.write_map(
        pbf=prep_pbf,
        out_map=first_map,
        bbox=area.bbox,
        profile=PROFILE_MAIN,
        band=area.zoom_main,
        classpath=classpath,
        threads=threads,
        heap=heap,
    )
    before = build.dump_tiles(first_map, area.zoom_main[0] + 1, classpath, tool_dir)

    dropped = 0
    if thin_enabled:
        over = over_budget(before, limit, area.points_per_record)
        if over:
            candidates = thin.collect_candidates(prep_opl, over)
            drop_ids = thin.select_drops(
                over,
                candidates,
                limit,
                frozenset(area.rules.protect),
            )
            thinned_opl = workdir / 'thinned.opl'
            dropped = len(drop_ids)
            thin.write_filtered(prep_opl, thinned_opl, drop_ids)
            thinned_pbf = workdir / 'thinned.pbf'
            build.opl_to_pbf(thinned_opl, thinned_pbf)
            build.write_map(
                pbf=thinned_pbf,
                out_map=final_map,
                bbox=area.bbox,
                profile=PROFILE_MAIN,
                band=area.zoom_main,
                classpath=classpath,
                threads=threads,
                heap=heap,
            )
        else:
            shutil.copy(first_map, final_map)
    else:
        shutil.copy(first_map, final_map)

    after = build.dump_tiles(final_map, area.zoom_main[0] + 1, classpath, tool_dir)
    over_target = over_budget(after, limit, area.points_per_record)
    over_limit = over_budget(after, HARD_LIMIT, area.points_per_record)

    out_map = outdir / area.filename(date)
    shutil.copy(final_map, out_map)

    overview_out: Path | None = None
    if area.overview:
        overview_map = workdir / 'overview.map'
        build.write_map(
            pbf=prep_pbf,
            out_map=overview_map,
            bbox=area.bbox,
            profile=PROFILE_OVERVIEW,
            band=area.zoom_overview,
            classpath=classpath,
            threads=threads,
            heap=heap,
        )
        overview_out = outdir / area.filename(date, overview=True)
        shutil.copy(overview_map, overview_out)

    result = BuildResult(
        map_path=out_map,
        overview_path=overview_out,
        tiles=after,
        tiles_before_thin=before,
        dropped_ways=dropped,
        prepare_summary=stats.summary(),
        budget=limit,
        tiles_over_budget=len(over_target),
        tiles_over_limit=len(over_limit),
    )
    if over_limit and not allow_over_budget:
        worst = result.worst_score
        msg = (
            f'{len(over_limit)} tile(s) still above the device limit after thinning '
            f'(worst score {worst:.0f} > {HARD_LIMIT}); the map would lose features on hardware. '
            f'Pass allow_over_budget to ship it anyway.'
        )
        raise BudgetError(msg)
    return result
