"""Build Nexus release entries from explicit case IDs and a committed script tree."""

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit


def entries(args):
    if not re.fullmatch("[0-9a-f]{40}", args.revision):
        raise ValueError(
            "Expected the complete reviewed Git commit, not a floating branch"
        )
    if not re.fullmatch("[a-zA-Z0-9_-]{1,120}", args.source_id):
        raise ValueError("Invalid source ID")
    if any(not re.fullmatch("[a-zA-Z0-9_-]+", case) for case in args.case_ids):
        raise ValueError("Invalid case ID")
    if len(set(args.case_ids)) != len(args.case_ids) or len(args.case_ids) > 512:
        raise ValueError("Select at most 512 unique cases per release")
    url = urlsplit(args.repo_url)
    if (
        url.password is not None
        or url.query
        or url.fragment
        or (url.scheme in ("https", "http") and url.username)
    ):
        raise ValueError("Use a repository URL without credentials or query parameters")

    def read(name):
        return subprocess.check_output(
            ["git", "-C", args.repo, "show", args.revision + ":" + name]
        )

    source = f"tests/{args.source_id}/source/"
    canonical = json.loads(read(source + "canonical.json"))
    columns, *rows = csv.reader(
        io.StringIO(read(source + "cases.csv").decode("utf-8-sig"), newline="")
    )
    sha = hashlib.sha256(
        json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
    if (
        columns != canonical["csv_columns"]
        or len(rows) != canonical["expected_count"]
        or canonical["requirement_id"] != args.source_id
        or canonical["content_sha256"] != sha
    ):
        raise ValueError("Source snapshot does not match the committed canonical file")
    lock = hashlib.sha256(read("native/package-lock.json")).hexdigest()
    target = (
        {"bundle_id": args.bundle_id}
        if args.bundle_id
        else {"base_url": args.base_url.rstrip("/")}
    )
    results = []
    for case in args.case_ids:
        matches = [row for row in rows if row and row[0] == case]
        if len(matches) != 1 or not read(f"native/{case}.spec.ts").strip():
            raise ValueError(
                f"{case}: expected one source row and a non-empty native spec"
            )
        row = dict(zip(columns, matches[0], strict=True))
        results.append(
            dict(
                project_id=args.project_id,
                app_id=args.app_id,
                env_profile=args.env_profile,
                env_surface=args.env_surface,
                sn=args.sn,
                revision=args.revision,
                repo_url=args.repo_url,
                source_id=args.source_id,
                case_id=case,
                title=row["title"].strip()[:180].strip(),
                lock_sha256=lock,
                source_sha256=sha,
                **target,
            )
        )
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repo", type=Path, required=True)
    cli.add_argument("--env-profile", default="test")
    for name in [
        "revision",
        "repo-url",
        "project-id",
        "app-id",
        "env-surface",
        "sn",
        "source-id",
    ]:
        cli.add_argument("--" + name, required=True)
    target = cli.add_mutually_exclusive_group(required=True)
    target.add_argument("--base-url")
    target.add_argument("--bundle-id")
    cli.add_argument("case_ids", nargs="+")
    try:
        print(json.dumps(entries(cli.parse_args()), ensure_ascii=False, indent=2))
    except (
        IndexError,
        KeyError,
        ValueError,
        OSError,
        subprocess.CalledProcessError,
    ) as error:
        cli.error(str(error))
