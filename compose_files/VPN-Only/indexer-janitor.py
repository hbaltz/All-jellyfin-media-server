#!/usr/bin/env python3
"""Keep Prowlarr's indexers healthy. Run from cron; Prowlarr syncs every change to Sonarr and Radarr.

Each run:
- tags every indexer "byparr", so Prowlarr can route it through Byparr when it meets a Cloudflare challenge;
- disables an indexer after DEAD_DAYS without a successful query, re-tests the ones it disabled and
  re-enables them once Prowlarr's test passes (indexers disabled by hand stay off);
- tries up to MAX_TESTS public French/English TV/movie indexers from Prowlarr's catalog and keeps those whose
  test and a real search pass, up to MAX_ENABLED active ones. A rejected candidate is retried after RETRY_DAYS.

Nothing configured by hand is ever deleted. --dry-run prints what would change and writes nothing.
"""

from __future__ import annotations

import argparse
import atexit
import datetime as dt
import json
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PROWLARR_API = "http://127.0.0.1:9696/api/v1"
DEAD_DAYS, RETRY_DAYS, MAX_ENABLED, MAX_TESTS = 7, 30, 30, 5
LANGUAGES, CATEGORIES = ("fr", "en"), {2000, 5000}  # Movies, TV
SKIPPED_NAMES = re.compile(r"hentai|xxx|porn|adult", re.I)
PROXY_TAG = "byparr"

Json = dict[str, Any]
Api = Callable[..., tuple[int, Any]]  # (path, body=None, method="GET") -> (HTTP status, JSON or error text)


def request(api_key: str, path: str, body: Json | None = None, method: str = "GET") -> tuple[int, Any]:
    """Call Prowlarr's API.

    Args:
        api_key: Prowlarr API key.
        path: API path after /api/v1/, query string included.
        body: JSON body to send, if any.
        method: HTTP method.

    Returns:
        The HTTP status and the decoded JSON response. An HTTP error returns its status and the start of
        its error text instead of raising.
    """
    http_request = urllib.request.Request(
        f"{PROWLARR_API}/{path}",
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"X-Api-Key": api_key, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(http_request, timeout=120) as response:  # a test through Byparr can take a minute
            content = response.read()
            return response.status, json.loads(content) if content else None
    except urllib.error.HTTPError as http_error:
        return http_error.code, http_error.read().decode(errors="replace")[:200]


def get(api: Api, path: str) -> Any:
    """Fetch data the run cannot continue without.

    Args:
        api: Function that calls Prowlarr's API.
        path: API path to GET.

    Returns:
        The decoded JSON response.

    Raises:
        RuntimeError: If Prowlarr does not answer 200.
    """
    status_code, payload = api(path)
    if status_code != 200:
        raise RuntimeError(f"GET {path} failed: {status_code} {payload}")
    return payload


def days_since(timestamp: str, now: dt.datetime) -> int:
    """Count whole days between an ISO timestamp from Prowlarr and now.

    Args:
        timestamp: ISO 8601 date or datetime; a "Z" suffix or no timezone at all both mean UTC.
        now: Current time, timezone-aware.

    Returns:
        The number of whole days elapsed.
    """
    moment = dt.datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.UTC)
    return (now - moment).days


def is_candidate(definition: Json, installed: set[str], tried: dict[str, str], now: dt.datetime) -> bool:
    """Decide whether an indexer from Prowlarr's catalog is worth testing.

    Args:
        definition: Indexer definition from Prowlarr's /indexer/schema.
        installed: Definition names of the indexers already in Prowlarr.
        tried: Definition name to the date this script last tried it.
        now: Current time, timezone-aware.

    Returns:
        True for a public French or English torrent indexer with movies or TV, not installed yet and not
        rejected in the last RETRY_DAYS.
    """
    capabilities = definition.get("capabilities") or {}
    categories = {category["id"] for category in capabilities.get("categories", [])}
    language = (definition.get("language") or "").split("-")[0]
    searchable_text = f"{definition['definitionName']} {definition['name']} {definition.get('description') or ''}"
    last_tried = tried.get(definition["definitionName"], "2000-01-01")
    return (
        definition["privacy"] == "public"
        and definition["protocol"] == "torrent"
        and language in LANGUAGES
        and bool(CATEGORIES & categories)
        and not SKIPPED_NAMES.search(searchable_text)
        and definition["definitionName"] not in installed
        and days_since(last_tried, now) >= RETRY_DAYS
    )


def save_state(path: Path, state: Json) -> None:
    """Write the state file atomically, so a crash mid-write never leaves it truncated.

    Args:
        path: State file to replace.
        state: State to write.
    """
    temporary_file = path.with_suffix(".tmp")
    temporary_file.write_text(json.dumps(state, indent=1))
    temporary_file.replace(path)


@dataclass
class Janitor:
    """One run of the janitor against Prowlarr.

    Attributes:
        api: Function that calls Prowlarr's API.
        dry_run: When True, log what would change and write nothing.
        state: {"disabled": [ids of indexers this script disabled], "tried": {definition name: "YYYY-MM-DD"}}.
        now: Time of the run, used for every date comparison and log line.
    """

    api: Api
    dry_run: bool
    state: Json
    now: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.UTC))

    def log(self, message: str) -> None:
        """Print a timestamped line for the cron log.

        Args:
            message: What happened.
        """
        prefix = "[dry-run] " if self.dry_run else ""
        print(f"{self.now:%Y-%m-%d %H:%M} {prefix}{message}", flush=True)

    def save(self, indexer: Json) -> bool:
        """Send an indexer's new settings to Prowlarr, unless this is a dry run.

        Args:
            indexer: Full indexer object, as returned by /indexer, with the changes applied.

        Returns:
            False when Prowlarr refuses the change (it is logged), True otherwise.
        """
        if self.dry_run:
            return True
        status_code, payload = self.api(f"indexer/{indexer['id']}?forceSave=true", indexer, "PUT")
        if status_code not in (200, 202):
            self.log(f"saving {indexer['name']} failed: {status_code} {payload}")
        return status_code in (200, 202)

    def passes_test(self, indexer: Json) -> bool:
        """Run Prowlarr's own test on an indexer, as if it were enabled.

        Args:
            indexer: Indexer object or catalog definition to test.

        Returns:
            True when Prowlarr's test passes.
        """
        status_code, _ = self.api("indexer/test", dict(indexer, enable=True), "POST")
        return status_code == 200

    def tag_all(self, indexers: list[Json], proxy_tag: list[int]) -> None:
        """Give every indexer the Byparr tag.

        Args:
            indexers: Indexers from /indexer; their tags are updated in place.
            proxy_tag: Id of the "byparr" tag as a one-item list, or empty if the tag does not exist.
        """
        for indexer in indexers:
            if proxy_tag and proxy_tag[0] not in indexer["tags"]:
                tags = indexer["tags"] + proxy_tag
                if self.save(dict(indexer, tags=tags)):
                    indexer["tags"] = tags
                    self.log(f"tagged {indexer['name']} {PROXY_TAG}")

    def heal(self, indexers: list[Json], failing: dict[int, Json]) -> None:
        """Disable indexers that have been failing for DEAD_DAYS and re-enable those that work again.

        Only indexers this script disabled are re-enabled; the ones disabled by hand stay off.

        Args:
            indexers: Indexers from /indexer; their "enable" flag is updated in place.
            failing: Indexer id to its entry in /indexerstatus.
        """
        # Drop ids the user has since deleted or re-enabled by hand, so this script never re-enables them later.
        disabled_ids = {indexer["id"] for indexer in indexers if not indexer["enable"]}
        ours = self.state["disabled"] = [
            indexer_id for indexer_id in self.state["disabled"] if indexer_id in disabled_ids
        ]
        for indexer in indexers:
            status = failing.get(indexer["id"])
            if indexer["id"] in ours:
                if self.passes_test(indexer) and self.save(dict(indexer, enable=True)):
                    indexer["enable"] = True
                    if not self.dry_run:
                        ours.remove(indexer["id"])
                    self.log(f"re-enabled {indexer['name']}: its test passes again")
            elif (
                indexer["enable"]
                and status
                and days_since(status["initialFailure"], self.now) >= DEAD_DAYS
                and self.save(dict(indexer, enable=False))
            ):
                indexer["enable"] = False
                if not self.dry_run:
                    ours.append(indexer["id"])
                self.log(f"disabled {indexer['name']}: no successful query since {status['initialFailure'][:10]}")

    def add_new(self, indexers: list[Json], proxy_tag: list[int]) -> None:
        """Try up to MAX_TESTS catalog indexers and keep the ones that work, up to MAX_ENABLED active.

        Args:
            indexers: Indexers from /indexer, after tag_all and heal.
            proxy_tag: Id of the "byparr" tag as a one-item list, or empty.
        """
        enabled = sum(indexer["enable"] for indexer in indexers)
        installed = {indexer["definitionName"] for indexer in indexers}
        profile_id = get(self.api, "appprofile")[0]["id"]
        catalog = get(self.api, "indexer/schema")
        candidates = [entry for entry in catalog if is_candidate(entry, installed, self.state["tried"], self.now)]
        tested = 0
        for definition in candidates[:MAX_TESTS]:
            if enabled >= MAX_ENABLED:
                break
            tested += 1
            new_indexer = {key: value for key, value in definition.items() if key != "presets"}
            new_indexer.update(enable=True, appProfileId=profile_id, priority=25, tags=proxy_tag)
            self.state["tried"][new_indexer["definitionName"]] = f"{self.now:%Y-%m-%d}"
            if not self.passes_test(new_indexer):
                self.log(f"skipped {new_indexer['name']}: test failed, retry in {RETRY_DAYS} days")
            elif self.dry_run:
                self.log(f"would add {new_indexer['name']}: test passed, a real search decides")
            elif self.add(new_indexer):
                enabled += 1
        self.log(f"{enabled} active indexers, {len(candidates) - tested} candidates left for later runs")

    def add(self, new_indexer: Json) -> bool:
        """Add an indexer, then keep it only if a real search through it returns results.

        Prowlarr's test can pass while real searches hit Cloudflare, so this runs the same empty search
        Sonarr and Radarr do.

        Args:
            new_indexer: Catalog definition filled in with profile, priority and tags.

        Returns:
            True when the indexer was added and kept.
        """
        status_code, created = self.api("indexer?forceSave=true", new_indexer, "POST")
        if status_code not in (200, 201):
            self.log(f"skipped {new_indexer['name']}: adding it failed: {status_code} {created}")
            return False
        status_code, results = self.api(f"search?query=&type=search&limit=20&indexerIds={created['id']}")
        if status_code == 200 and results:
            self.log(
                f"added {new_indexer['name']}: public, {new_indexer.get('language')}, test and a real search passed"
            )
            return True
        self.api(f"indexer/{created['id']}", None, "DELETE")  # only ever our own fresh, never-working addition
        self.log(f"skipped {new_indexer['name']}: a real search failed, retry in {RETRY_DAYS} days")
        return False

    def run(self) -> None:
        """Tag, heal, then look for new indexers.

        Raises:
            RuntimeError: If Prowlarr does not return its indexers, statuses, tags, profiles or catalog.
        """
        indexers = get(self.api, "indexer")
        failing = {status["indexerId"]: status for status in get(self.api, "indexerstatus")}
        proxy_tag = [tag["id"] for tag in get(self.api, "tag") if tag["label"] == PROXY_TAG]
        self.tag_all(indexers, proxy_tag)
        self.heal(indexers, failing)
        self.add_new(indexers, proxy_tag)


def main(argv: list[str] | None = None) -> int:
    """Read the API key and state, run the janitor and save the state.

    Args:
        argv: Command-line arguments, sys.argv[1:] when None.

    Returns:
        0 on success, 1 when Prowlarr could not be reached or refused a required request.
    """
    parser = argparse.ArgumentParser(description="Keep Prowlarr's indexers healthy.")
    parser.add_argument("--dry-run", action="store_true", help="print what would change, write nothing")
    arguments = parser.parse_args(argv)

    common_path = re.search(r"^COMMON_PATH=(\S+)", (HERE / ".env").read_text(), re.M)
    if not common_path:
        sys.exit(f"COMMON_PATH is missing from {HERE / '.env'}")
    configs = Path(common_path.group(1)) / "configs"
    api_key = re.search(r"<ApiKey>([^<]+)", (configs / "prowlarr/config.xml").read_text())
    if not api_key:
        sys.exit("no <ApiKey> in Prowlarr's config.xml")

    state_file = configs / "indexer-janitor.json"
    state = json.loads(state_file.read_text()) if state_file.exists() else {"disabled": [], "tried": {}}
    if not arguments.dry_run:  # also on a crash, so an indexer disabled by this run is never forgotten
        atexit.register(save_state, state_file, state)

    janitor = Janitor(partial(request, api_key.group(1)), arguments.dry_run, state)
    try:
        janitor.run()
    except (urllib.error.URLError, TimeoutError, RuntimeError) as error:
        janitor.log(f"stopped: {getattr(error, 'reason', error)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
