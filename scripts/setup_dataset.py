#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import shutil
import sys
import urllib.request
import zipfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
MATCHES_DIR = DATA_DIR / "json"
REGISTER_DIR = DATA_DIR / "register"
INDEX_PATH = DATA_DIR / "index.json"
README_PATH = DATA_DIR / "README.txt"
MARKER_PATH = DATA_DIR / ".extract_complete"

ARCHIVE_URL = "https://cricsheet.org/downloads/all_json.zip"
PEOPLE_URL = "https://cricsheet.org/register/people.csv"
ARCHIVE_PATH = RAW_DIR / "all_json.zip"
PEOPLE_PATH = REGISTER_DIR / "people.csv"


def log(message: str) -> None:
    print(message, flush=True)


def ensure_dirs() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    MATCHES_DIR.mkdir(parents=True, exist_ok=True)
    REGISTER_DIR.mkdir(parents=True, exist_ok=True)


def download(url: str, destination: Path) -> None:
    if destination.exists():
        log(f"Using existing {destination.relative_to(ROOT)}")
        return

    log(f"Downloading {url}")
    with urllib.request.urlopen(url) as response, destination.open("wb") as output:
        shutil.copyfileobj(response, output)

    size_mb = destination.stat().st_size / (1024 * 1024)
    log(f"Saved {destination.relative_to(ROOT)} ({size_mb:.1f} MB)")


def adopt_root_archive() -> None:
    legacy_path = ROOT / "all_json.zip"
    if legacy_path.exists() and not ARCHIVE_PATH.exists():
        legacy_path.replace(ARCHIVE_PATH)


def extract_archive(force_extract: bool) -> None:
    if MARKER_PATH.exists() and not force_extract:
        log("Archive already extracted")
        return

    if force_extract:
        log("Re-extracting archive contents")
        for child in MATCHES_DIR.glob("*.json"):
            child.unlink()
        if README_PATH.exists():
            README_PATH.unlink()

    log("Extracting JSON matches")
    with zipfile.ZipFile(ARCHIVE_PATH) as archive:
        json_members = [name for name in archive.namelist() if name.endswith(".json")]
        for index, name in enumerate(json_members, start=1):
            target = MATCHES_DIR / Path(name).name
            with archive.open(name) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)
            if index % 2500 == 0:
                log(f"Extracted {index}/{len(json_members)} matches")

        with archive.open("README.txt") as source, README_PATH.open("wb") as output:
            shutil.copyfileobj(source, output)

    MARKER_PATH.write_text(
        json.dumps(
            {
                "archive": ARCHIVE_PATH.name,
                "archive_size": ARCHIVE_PATH.stat().st_size,
                "extracted_at": datetime.now(UTC).isoformat(),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    log("Extraction complete")


def outcome_summary(info: dict) -> str | None:
    outcome = info.get("outcome") or {}
    winner = outcome.get("winner")
    margin = outcome.get("by") or {}

    if winner and "runs" in margin:
        return f"{winner} won by {margin['runs']} runs"
    if winner and "wickets" in margin:
        return f"{winner} won by {margin['wickets']} wickets"
    if winner:
        return f"{winner} won"
    if outcome.get("result"):
        return str(outcome["result"])
    if outcome.get("method"):
        return str(outcome["method"])
    return None


def event_name(info: dict) -> str | None:
    event = info.get("event")
    if isinstance(event, dict):
        return event.get("name")
    if isinstance(event, str):
        return event
    return None


def build_match_entry(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)

    info = payload.get("info") or {}
    dates = info.get("dates") or []
    teams = info.get("teams") or []

    return {
        "id": path.stem,
        "file": f"/matches/{path.name}",
        "start_date": dates[0] if dates else None,
        "dates": dates,
        "teams": teams,
        "gender": info.get("gender"),
        "match_type": info.get("match_type"),
        "team_type": info.get("team_type"),
        "season": info.get("season"),
        "event_name": event_name(info),
        "venue": info.get("venue"),
        "city": info.get("city"),
        "balls_per_over": info.get("balls_per_over"),
        "outcome": outcome_summary(info),
    }


def build_index() -> None:
    match_files = sorted(MATCHES_DIR.glob("*.json"))
    total = len(match_files)
    if not total:
        raise RuntimeError("No extracted match files found under data/json")

    log(f"Building index for {total} matches")

    matches: list[dict] = []
    match_type_counts: Counter[str] = Counter()
    gender_counts: Counter[str] = Counter()
    team_type_counts: Counter[str] = Counter()

    for index, path in enumerate(match_files, start=1):
        entry = build_match_entry(path)
        matches.append(entry)

        if entry["match_type"]:
            match_type_counts[str(entry["match_type"])] += 1
        if entry["gender"]:
            gender_counts[str(entry["gender"])] += 1
        if entry["team_type"]:
            team_type_counts[str(entry["team_type"])] += 1

        if index % 2500 == 0:
            log(f"Indexed {index}/{total} matches")

    matches.sort(
        key=lambda match: (
            match["start_date"] or "",
            match["id"],
        ),
        reverse=True,
    )

    document = {
        "generated_at": datetime.now(UTC).isoformat(),
        "matches_count": total,
        "latest_match_date": matches[0]["start_date"] if matches else None,
        "match_type_counts": dict(sorted(match_type_counts.items())),
        "gender_counts": dict(sorted(gender_counts.items())),
        "team_type_counts": dict(sorted(team_type_counts.items())),
        "matches": matches,
    }

    INDEX_PATH.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    log(f"Wrote {INDEX_PATH.relative_to(ROOT)}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download and index Cricsheet matches")
    parser.add_argument(
        "--force-extract",
        action="store_true",
        help="Delete extracted match JSON and extract again from the archive",
    )
    parser.add_argument(
        "--reindex",
        action="store_true",
        help="Rebuild the index even if it already exists",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    ensure_dirs()
    adopt_root_archive()
    download(ARCHIVE_URL, ARCHIVE_PATH)
    download(PEOPLE_URL, PEOPLE_PATH)
    extract_archive(force_extract=args.force_extract)

    if args.reindex or not INDEX_PATH.exists():
        build_index()
    else:
        log("Using existing data/index.json")

    log("Dataset is ready")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nInterrupted", file=sys.stderr)
        raise SystemExit(130)
