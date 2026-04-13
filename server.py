#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import mimetypes
import posixpath
from dataclasses import dataclass
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
PUBLIC_DIR = ROOT / "public"
MATCHES_DIR = DATA_DIR / "json"
INDEX_PATH = DATA_DIR / "index.json"


@dataclass
class MatchIndex:
    summary: dict
    matches: list[dict]

    @classmethod
    def load(cls) -> "MatchIndex":
        if not INDEX_PATH.exists():
            raise FileNotFoundError(
                "Missing data/index.json. Run `python3 scripts/setup_dataset.py` first."
            )

        payload = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
        summary = {
            "generated_at": payload.get("generated_at"),
            "matches_count": payload.get("matches_count", 0),
            "latest_match_date": payload.get("latest_match_date"),
            "match_type_counts": payload.get("match_type_counts", {}),
            "gender_counts": payload.get("gender_counts", {}),
            "team_type_counts": payload.get("team_type_counts", {}),
        }
        return cls(summary=summary, matches=payload.get("matches", []))


def make_handler(index: MatchIndex):
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/summary":
                self.send_json(index.summary)
                return

            if path == "/api/matches":
                self.handle_matches(parsed.query)
                return

            if path.startswith("/api/matches/"):
                match_id = path.rsplit("/", 1)[-1]
                self.handle_match(match_id)
                return

            if path.startswith("/matches/"):
                self.serve_match_file(path)
                return

            self.serve_static(path)

        def handle_matches(self, query_string: str) -> None:
            params = parse_qs(query_string)
            q = (params.get("q", [""])[0]).strip().lower()
            team = (params.get("team", [""])[0]).strip().lower()
            match_type = (params.get("match_type", [""])[0]).strip().lower()
            gender = (params.get("gender", [""])[0]).strip().lower()
            page = max(int(params.get("page", ["1"])[0]), 1)
            page_size = min(max(int(params.get("page_size", ["50"])[0]), 1), 250)

            filtered = []
            for match in index.matches:
                teams = [team_name.lower() for team_name in match.get("teams", [])]
                haystack = " ".join(
                    [
                        match.get("id", ""),
                        match.get("event_name") or "",
                        match.get("venue") or "",
                        match.get("city") or "",
                        " ".join(match.get("teams", [])),
                    ]
                ).lower()

                if q and q not in haystack:
                    continue
                if team and team not in teams:
                    continue
                if match_type and (match.get("match_type") or "").lower() != match_type:
                    continue
                if gender and (match.get("gender") or "").lower() != gender:
                    continue

                filtered.append(match)

            start = (page - 1) * page_size
            end = start + page_size

            self.send_json(
                {
                    "page": page,
                    "page_size": page_size,
                    "total": len(filtered),
                    "matches": filtered[start:end],
                }
            )

        def handle_match(self, match_id: str) -> None:
            for match in index.matches:
                if match["id"] == match_id:
                    self.send_json(match)
                    return
            self.send_error(HTTPStatus.NOT_FOUND, "Match not found")

        def serve_match_file(self, raw_path: str) -> None:
            filename = posixpath.basename(raw_path)
            target = (MATCHES_DIR / filename).resolve()
            if not str(target).startswith(str(MATCHES_DIR.resolve())) or not target.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(target.stat().st_size))
            self.end_headers()
            with target.open("rb") as handle:
                self.wfile.write(handle.read())

        def serve_static(self, raw_path: str) -> None:
            relative = raw_path.lstrip("/") or "index.html"
            target = (PUBLIC_DIR / relative).resolve()
            if not str(target).startswith(str(PUBLIC_DIR.resolve())) or not target.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return

            content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            payload = target.read_bytes()

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def send_json(self, payload: dict) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve the local Cricsheet dataset")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host")
    parser.add_argument("--port", default=8000, type=int, help="Bind port")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    index = MatchIndex.load()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(index))
    print(f"Serving {index.summary['matches_count']} matches at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
