#!/usr/bin/env bash
# Maps, and the toolchain they need. Two families of target here: the Python
# side (lint / types / tests) is what CI's test job runs, the map side needs
# osmium, osmosis and a JDK and is only exercised by the scheduled workflow.

set shell := ["bash", "-c"]

CARGO := just --justfile {{justfile()}} --working-directory {{invocation_directory()}}
PY := .venv/bin/python3
PIP := {{PY}} -m pip
AREAS := areas
WORK := work
DIST := dist

default:
    @just --list

# --- setup -------------------------------------------------------------------

setup:
    #!/usr/bin/env bash
    set -euo pipefail
    host=""
    for candidate in python3 python; do
        if command -v "$candidate" >/dev/null 2>&1; then host="$candidate"; break; fi
    done
    if [ -z "$host" ]; then
        echo "No python3 on PATH. Install Python 3.11+ and re-run 'just setup'." >&2
        exit 1
    fi
    "$host" -m venv .venv
    .venv/bin/python3 -m pip install --upgrade pip
    .venv/bin/python3 -m pip install -r requirements-dev.txt
    .venv/bin/python3 -m pip install -e ".[budget]"

doctor:
    #!/usr/bin/env bash
    echo "python:  $({{PY}} -V 2>/dev/null || echo 'missing - run just setup')"
    echo "osmium:  $(osmium --version 2>&1 | head -1 || echo 'missing - needed for map builds')"
    echo "java:    $(java -version 2>&1 | head -1 || echo 'missing - needed for map builds')"

# --- quality -----------------------------------------------------------------

lint:
    {{PY}} -m ruff check src tests

format:
    {{PY}} -m ruff format src tests

format-check:
    {{PY}} -m ruff format --check src tests

typecheck:
    {{PY}} -m mypy

test:
    {{PY}} -m pytest -q

coverage:
    {{PY}} -m pytest -q --cov --cov-report=term-missing

# What CI's test job runs, in one command.
check: lint format-check typecheck coverage

# --- maps --------------------------------------------------------------------

# List the areas this checkout can build.
areas:
    {{PY}} -m igpsport_mapgen.cli --areas {{AREAS}} areas

# Build one area locally. Needs osmium + java + the two jars:
#   MAPSFORGE_WRITER=/path/writer.jar MAPSFORGE_READER=/path/reader.jar just build
build *ARGS:
    #!/usr/bin/env bash
    set -euo pipefail
    writer="${MAPSFORGE_WRITER:?set MAPSFORGE_WRITER to mapsforge-map-writer-*-jar-with-dependencies.jar}"
    reader="${MAPSFORGE_READER:?set MAPSFORGE_READER to mapsforge-map-*-0.25.0.jar}"
    reader2="${MAPSFORGE_CORE:?set MAPSFORGE_CORE to mapsforge-core-*-0.25.0.jar}"
    reader3="${MAPSFORGE_READER_API:?set MAPSFORGE_READER_API to mapsforge-map-reader-*-0.25.0.jar}"
    javac -cp "$reader3:$reader2:$reader" tools/DumpMap.java
    {{PY}} -m igpsport_mapgen.cli --areas {{AREAS}} build \
        --writer-jar "$writer" --reader-jar "$reader3" --reader-jar "$reader2" --reader-jar "$reader" \
        --workdir {{WORK}} --outdir {{DIST}} --threads "$(nproc)" {{ARGS}}

# --- housekeeping ------------------------------------------------------------

clean:
    rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage* {{WORK}} {{DIST}}

.PHONY: default setup doctor lint format format-check typecheck test coverage check areas build clean
