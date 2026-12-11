#!/usr/bin/env python3
"""Upstream release detector, policy evaluator, and Dockerfile version updater."""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[2]
READ_VERSION_SCRIPT = ROOT_DIR / ".github" / "scripts" / "read-version.sh"

OCI_TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
ARG_VERSION_LINE_RE = re.compile(
    r'^(?P<head>[ \t]*ARG[ \t]+VERSION=)(?P<quote>["\']?)(?P<val>[^ \t#\r\n"\']+)(?P=quote)(?P<tail>[ \t]*(?:#[^\r\n]*)?)(?P<eol>\r?\n?)$'
)


@dataclasses.dataclass(frozen=True)
class Candidate:
    version: str
    tag: str
    published_at: dt.datetime
    prerelease: bool
    url: str


def github_token() -> str | None:
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None


def http_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    use_github_auth: bool = False,
) -> Any:
    headers = {
        "User-Agent": "uniqrn-container-lib-upstream-tracker",
        "Accept": "application/vnd.github+json",
    }
    if use_github_auth:
        headers["X-GitHub-Api-Version"] = "2022-11-28"
        token = github_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"

    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_iso8601(value: str) -> dt.datetime:
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def verify_url_reachable(url: str) -> bool:
    headers = {"User-Agent": "uniqrn-container-lib-upstream-tracker"}
    for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
        req = urllib.request.Request(url, headers={**headers, **extra}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return 200 <= resp.status < 300
        except urllib.error.HTTPError as err:
            if method == "HEAD" and err.code in (403, 405):
                continue
            return False
        except urllib.error.URLError:
            return False
    return False


# ---------------------------------------------------------------------------
# Layer 1: Source Adapters
# ---------------------------------------------------------------------------


def fetch_github_releases(source: dict[str, Any]) -> list[Candidate]:
    repo = source["repo"]
    tag_prefix = source.get("tag_prefix", "")
    per_page = int(source.get("per_page", 30))
    url = f"https://api.github.com/repos/{repo}/releases?per_page={per_page}"
    releases = http_json(url, use_github_auth=True)

    candidates: list[Candidate] = []
    for rel in releases:
        if rel.get("draft"):
            continue
        tag = rel.get("tag_name") or ""
        if tag_prefix:
            if not tag.startswith(tag_prefix):
                continue
            version = tag[len(tag_prefix) :]
        else:
            version = tag
        timestamp = rel.get("published_at") or rel.get("created_at")
        if not timestamp:
            continue
        candidates.append(
            Candidate(
                version=version,
                tag=tag,
                published_at=parse_iso8601(timestamp),
                prerelease=bool(rel.get("prerelease")),
                url=rel.get("html_url") or f"https://github.com/{repo}/releases/tag/{tag}",
            )
        )
    return candidates


def fetch_github_tags(source: dict[str, Any]) -> list[Candidate]:
    repo = source["repo"]
    owner, name = repo.split("/", 1)
    tag_prefix = source.get("tag_prefix", "")
    first = int(source.get("per_page", 30))

    query = """
    query($owner: String!, $name: String!, $first: Int!) {
      repository(owner: $owner, name: $name) {
        refs(refPrefix: "refs/tags/", first: $first, orderBy: {field: TAG_COMMIT_DATE, direction: DESC}) {
          nodes {
            name
            target {
              ... on Commit { committedDate }
              ... on Tag {
                tagger { date }
                target { ... on Commit { committedDate } }
              }
            }
          }
        }
      }
    }
    """
    data = http_json(
        "https://api.github.com/graphql",
        method="POST",
        payload={"query": query, "variables": {"owner": owner, "name": name, "first": first}},
        use_github_auth=True,
    )
    if data.get("errors"):
        raise RuntimeError(f"GitHub GraphQL error for {repo}: {data['errors']}")

    nodes = data["data"]["repository"]["refs"]["nodes"]
    candidates: list[Candidate] = []
    for node in nodes:
        tag = node["name"]
        if tag_prefix:
            if not tag.startswith(tag_prefix):
                continue
            version = tag[len(tag_prefix) :]
        else:
            version = tag
        target = node.get("target") or {}
        timestamp = (
            target.get("committedDate")
            or (target.get("tagger") or {}).get("date")
            or (target.get("target") or {}).get("committedDate")
        )
        if not timestamp:
            continue
        candidates.append(
            Candidate(
                version=version,
                tag=tag,
                published_at=parse_iso8601(timestamp),
                prerelease=False,
                url=f"https://github.com/{repo}/releases/tag/{tag}",
            )
        )
    return candidates


def fetch_candidates(source: dict[str, Any]) -> list[Candidate]:
    source_type = source["type"]
    if source_type == "github-release":
        return fetch_github_releases(source)
    if source_type == "github-tag":
        return fetch_github_tags(source)
    raise ValueError(f"Unsupported source type: {source_type}")


# ---------------------------------------------------------------------------
# Layer 2: Version Parsing & Policy Engine
# ---------------------------------------------------------------------------


def parse_version(version: str, versioning: dict[str, Any]) -> tuple[tuple[int, ...], bool] | None:
    scheme = versioning.get("scheme", "semver")
    prefix = versioning.get("prefix", "")
    if not version.startswith(prefix):
        return None
    body = version[len(prefix) :]

    if scheme == "semver":
        match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?", body)
        if not match:
            return None
        nums = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
        is_pre = match.group(4) is not None
        return nums, is_pre

    if scheme == "calver":
        match = re.fullmatch(r"(\d{4})\.(\d+)(?:\.(\d+))?", body)
        if not match:
            return None
        nums = (int(match.group(1)), int(match.group(2)), int(match.group(3) or 0))
        return nums, False

    raise ValueError(f"Unsupported versioning scheme: {scheme}")


def select_candidate(
    *,
    current_version: str,
    candidates: list[Candidate],
    versioning: dict[str, Any],
    policy: dict[str, Any],
    verify_url_template: str | None = None,
    now: dt.datetime | None = None,
) -> Candidate | None:
    now = now or dt.datetime.now(dt.timezone.utc)
    cur_parsed = parse_version(current_version, versioning)
    if cur_parsed is None:
        raise ValueError(
            f"Current version '{current_version}' does not match versioning config {versioning}"
        )
    cur_nums, _ = cur_parsed

    track = policy.get("track", "latest")
    if track not in ("latest", "major-pin", "minor-pin"):
        raise ValueError(f"Unsupported policy.track: {track}")
    min_age = dt.timedelta(days=float(policy.get("min_age_days", 0)))
    allow_prerelease = bool(policy.get("allow_prerelease", False))

    eligible: list[tuple[tuple[int, ...], Candidate]] = []
    for cand in candidates:
        if not OCI_TAG_RE.match(cand.version):
            continue
        parsed = parse_version(cand.version, versioning)
        if parsed is None:
            continue
        cand_nums, suffix_pre = parsed
        is_pre = cand.prerelease or suffix_pre
        if is_pre and not allow_prerelease:
            continue
        if track == "major-pin" and cand_nums[:1] != cur_nums[:1]:
            continue
        if track == "minor-pin" and cand_nums[:2] != cur_nums[:2]:
            continue
        if cand_nums <= cur_nums:
            continue
        if now - cand.published_at < min_age:
            continue
        eligible.append((cand_nums, cand))

    eligible.sort(key=lambda item: item[0], reverse=True)

    for _, cand in eligible:
        if verify_url_template:
            check_url = verify_url_template.format(
                version=cand.version,
                version_no_v=cand.version.lstrip("v"),
                tag=cand.tag,
            )
            if not verify_url_reachable(check_url):
                continue
        return cand

    return None


# ---------------------------------------------------------------------------
# Dockerfile Interface Helpers
# ---------------------------------------------------------------------------


def read_dockerfile_version(dockerfile: Path) -> str:
    proc = subprocess.run(
        [str(READ_VERSION_SCRIPT), str(dockerfile)],
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def update_dockerfile_version(dockerfile: Path, new_version: str) -> None:
    if not OCI_TAG_RE.match(new_version):
        raise ValueError(f"Invalid OCI tag version: {new_version}")

    lines = dockerfile.read_text(encoding="utf-8").splitlines(keepends=True)
    matched_indices: list[int] = []
    updated_lines: list[str] = []

    for idx, line in enumerate(lines):
        match = ARG_VERSION_LINE_RE.match(line)
        if match:
            matched_indices.append(idx)
            updated_lines.append(
                f"{match.group('head')}{match.group('quote')}{new_version}"
                f"{match.group('quote')}{match.group('tail')}{match.group('eol')}"
            )
        else:
            updated_lines.append(line)

    if len(matched_indices) != 1:
        raise ValueError(
            f"Expected exactly one ARG VERSION=... line in {dockerfile}, found {len(matched_indices)}"
        )

    dockerfile.write_text("".join(updated_lines), encoding="utf-8")

    verified = read_dockerfile_version(dockerfile)
    if verified != new_version:
        raise RuntimeError(
            f"Post-update verification failed for {dockerfile}: got '{verified}', expected '{new_version}'"
        )


# ---------------------------------------------------------------------------
# CLI Commands
# ---------------------------------------------------------------------------


def cmd_check(args: argparse.Namespace) -> int:
    config_path = Path(args.config)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    apps: dict[str, dict[str, Any]] = config.get("apps", {})

    if args.app:
        if args.app not in apps:
            print(f"App '{args.app}' not found in {config_path}", file=sys.stderr)
            return 2
        selected_apps = {args.app: apps[args.app]}
    else:
        selected_apps = apps

    now = dt.datetime.now(dt.timezone.utc)
    results: list[dict[str, Any]] = []
    had_error = False

    for app_name, spec in selected_apps.items():
        dockerfile = spec.get("dockerfile", f"{app_name}/Dockerfile")
        workflow = spec.get("workflow", f"{app_name}.yml")
        delivery = spec.get("delivery", "pr")
        if delivery not in ("auto-merge", "pr"):
            had_error = True
            results.append(
                {
                    "app": app_name,
                    "status": "error",
                    "error": f"Unsupported delivery mode: {delivery}",
                }
            )
            continue

        try:
            current_version = read_dockerfile_version(ROOT_DIR / dockerfile)
            candidates = fetch_candidates(spec["source"])
            chosen = select_candidate(
                current_version=current_version,
                candidates=candidates,
                versioning=spec.get("versioning", {}),
                policy=spec.get("policy", {}),
                verify_url_template=spec["source"].get("verify_url"),
                now=now,
            )
            if chosen is None:
                results.append(
                    {
                        "app": app_name,
                        "status": "up-to-date",
                        "dockerfile": dockerfile,
                        "workflow": workflow,
                        "delivery": delivery,
                        "current_version": current_version,
                        "new_version": None,
                        "policy": spec.get("policy", {}),
                    }
                )
            else:
                results.append(
                    {
                        "app": app_name,
                        "status": "update-available",
                        "dockerfile": dockerfile,
                        "workflow": workflow,
                        "delivery": delivery,
                        "current_version": current_version,
                        "new_version": chosen.version,
                        "tag": chosen.tag,
                        "published_at": chosen.published_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "release_url": chosen.url,
                        "policy": spec.get("policy", {}),
                    }
                )
        except Exception as exc:  # noqa: BLE001
            had_error = True
            results.append(
                {
                    "app": app_name,
                    "status": "error",
                    "dockerfile": dockerfile,
                    "workflow": workflow,
                    "delivery": delivery,
                    "error": str(exc),
                }
            )

    payload = {
        "checked_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "results": results,
    }
    serialized = json.dumps(payload, indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(serialized, encoding="utf-8")
    else:
        sys.stdout.write(serialized)

    return 1 if had_error else 0


def cmd_update_dockerfile(args: argparse.Namespace) -> int:
    update_dockerfile_version(Path(args.dockerfile), args.version)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Upstream tracking tool")
    sub = parser.add_subparsers(dest="command", required=True)

    check_p = sub.add_parser("check", help="Check configured upstreams for updates")
    check_p.add_argument("--config", default=".github/upstreams.json")
    check_p.add_argument("--app", default="", help="Check only a single app")
    check_p.add_argument("--output", default="", help="Write JSON report to file")
    check_p.set_defaults(func=cmd_check)

    upd_p = sub.add_parser("update-dockerfile", help="Update ARG VERSION in a Dockerfile")
    upd_p.add_argument("--dockerfile", required=True)
    upd_p.add_argument("--version", required=True)
    upd_p.set_defaults(func=cmd_update_dockerfile)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
