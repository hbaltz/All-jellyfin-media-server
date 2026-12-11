"""Tests for indexer-janitor.py. Run: python3 -m pytest compose_files/VPN-Only/"""

from __future__ import annotations

import datetime as dt
import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

_spec = importlib.util.spec_from_file_location("indexer_janitor", Path(__file__).with_name("indexer-janitor.py"))
assert _spec and _spec.loader
janitor_module = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = janitor_module  # dataclasses look their module up here
_spec.loader.exec_module(janitor_module)

NOW = dt.datetime(2026, 12, 11, 12, 0, tzinfo=dt.UTC)


class FakeProwlarr:
    """Stands in for Prowlarr's API: answers GETs from canned data and records every call."""

    def __init__(self, responses: dict[str, Any], test_passes: bool = True) -> None:
        """Set up the fake.

        Args:
            responses: Path to the JSON a GET on that path returns.
            test_passes: Whether POST /indexer/test succeeds.
        """
        self.responses = responses
        self.test_passes = test_passes
        self.calls: list[tuple[str, str]] = []

    def __call__(self, path: str, body: Any = None, method: str = "GET") -> tuple[int, Any]:
        """Record the call and answer it.

        Args:
            path: API path.
            body: JSON body, ignored.
            method: HTTP method.

        Returns:
            The HTTP status and the canned JSON.
        """
        self.calls.append((method, path))
        if path == "indexer/test":
            return (200 if self.test_passes else 400), None
        return 200, self.responses.get(path)

    def writes(self) -> list[tuple[str, str]]:
        """List the calls that would change Prowlarr (its test endpoint changes nothing).

        Returns:
            The (method, path) pairs other than GETs and indexer tests.
        """
        return [call for call in self.calls if call[0] != "GET" and call[1] != "indexer/test"]


def make_definition(**overrides: Any) -> dict[str, Any]:
    """Build a catalog definition that passes every filter, then apply overrides.

    Args:
        **overrides: Fields to replace.

    Returns:
        The definition.
    """
    definition = {
        "definitionName": "goodtracker",
        "name": "Good Tracker",
        "description": "",
        "privacy": "public",
        "protocol": "torrent",
        "language": "fr-FR",
        "capabilities": {"categories": [{"id": 2000}]},
    }
    definition.update(overrides)
    return definition


def make_indexer(indexer_id: int, enable: bool = True, tags: list[int] | None = None) -> dict[str, Any]:
    """Build an installed indexer.

    Args:
        indexer_id: Indexer id.
        enable: Whether it is enabled.
        tags: Its tag ids.

    Returns:
        The indexer.
    """
    return {
        "id": indexer_id,
        "name": f"tracker {indexer_id}",
        "definitionName": f"def{indexer_id}",
        "enable": enable,
        "tags": tags or [],
    }


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, True),
        ({"privacy": "private"}, False),
        ({"protocol": "usenet"}, False),
        ({"language": "de-DE"}, False),
        ({"language": None}, False),
        ({"capabilities": {"categories": [{"id": 3000}]}}, False),
        ({"capabilities": None}, False),
        ({"description": "adult content"}, False),
    ],
)
def test_is_candidate_filters(overrides: dict[str, Any], expected: bool) -> None:
    """Use case: the janitor picks which catalog indexers are worth testing.

    Given a catalog definition that differs from a good one in a single field,
    when the janitor filters the catalog,
    then only public French/English torrent indexers with movies or TV, and no adult ones, are kept.
    """
    assert janitor_module.is_candidate(make_definition(**overrides), set(), {}, NOW) is expected


def test_is_candidate_skips_installed_and_recently_tried() -> None:
    """Use case: the janitor does not retry the same indexer every run.

    Given an indexer already installed, or one rejected 10 days ago, or one rejected 40 days ago,
    when the janitor filters the catalog,
    then the first two are skipped and the third is tried again (RETRY_DAYS is 30).
    """
    definition = make_definition()
    assert not janitor_module.is_candidate(definition, {"goodtracker"}, {}, NOW)
    assert not janitor_module.is_candidate(definition, set(), {"goodtracker": "2026-12-01"}, NOW)
    assert janitor_module.is_candidate(definition, set(), {"goodtracker": "2026-11-01"}, NOW)


def test_days_since_accepts_prowlarr_formats() -> None:
    """Use case: the janitor measures how long an indexer has been failing or since it was tried.

    Given a Prowlarr timestamp ending in "Z" and a plain date from the state file,
    when the janitor counts the days up to now,
    then both read as UTC and give the same 10 days.
    """
    assert janitor_module.days_since("2026-12-01T12:00:00Z", NOW) == 10
    assert janitor_module.days_since("2026-12-01", NOW) == 10


def test_dry_run_never_writes() -> None:
    """Use case: I run the janitor with --dry-run to see what it would do.

    Given an untagged indexer failing for 40 days, an indexer it disabled earlier and a good catalog entry,
    when the janitor runs in dry-run mode,
    then it sends no change to Prowlarr and leaves its state file untouched.
    """
    prowlarr = FakeProwlarr(
        {
            "indexer": [make_indexer(1), make_indexer(2, enable=False)],
            "indexerstatus": [{"indexerId": 1, "initialFailure": "2026-11-01T00:00:00Z"}],
            "tag": [{"id": 7, "label": "byparr"}],
            "appprofile": [{"id": 1}],
            "indexer/schema": [make_definition()],
        }
    )
    state: dict[str, Any] = {"disabled": [2], "tried": {}}
    janitor_module.Janitor(prowlarr, True, state, NOW).run()
    assert prowlarr.writes() == []
    assert state["disabled"] == [2]


def test_heal_disables_dead_and_reenables_only_its_own() -> None:
    """Use case: the janitor cleans up dead indexers without overriding my own choices.

    Given an indexer failing for 40 days, one the janitor disabled earlier and one I disabled by hand,
    when the janitor heals the list and every test passes,
    then the dead one is disabled and remembered, its own is re-enabled, and mine stays off.
    """
    dead, ours, by_hand = make_indexer(1), make_indexer(2, enable=False), make_indexer(3, enable=False)
    prowlarr = FakeProwlarr({})
    state: dict[str, Any] = {"disabled": [2], "tried": {}}
    janitor = janitor_module.Janitor(prowlarr, False, state, NOW)
    janitor.heal([dead, ours, by_hand], {1: {"indexerId": 1, "initialFailure": "2026-11-01T00:00:00Z"}})
    assert (dead["enable"], ours["enable"], by_hand["enable"]) == (False, True, False)
    assert state["disabled"] == [1]
    assert ("PUT", "indexer/3?forceSave=true") not in prowlarr.calls
