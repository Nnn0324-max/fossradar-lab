"""Measure the fixed seven-repository skill inventory without running its code."""

import argparse
import csv
import json
import re
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import tiktoken
import yaml


@dataclass(frozen=True)
class Repository:
    directory: str
    slug: str
    revision: str
    skill_root: str


REPOSITORIES = (
    Repository("superpowers", "obra/superpowers",
               "22f0b463e7a5e579904dd6211a520321035526f7", "skills"),
    Repository("ecc", "affaan-m/ECC",
               "4adeee6732a12d1540f49a4d50a38ce8c97f9a53", "skills"),
    Repository("ui-ux-pro-max", "nextlevelbuilder/ui-ux-pro-max-skill",
               "a38d04c3d5c298c851dbe5e6ee1965ee3de42cb5", ".claude/skills"),
    Repository("waza", "tw93/Waza",
               "cf99ad7c39079bfe3f333f2e21a9b66de2b6400b", "skills"),
    Repository("anthropic-skills", "anthropics/skills",
               "c82f95bc9d46711013adb11f692bcd915f559ce0", "skills"),
    Repository("cc-safety-net", "kenryu42/cc-safety-net",
               "267e8d083eccd0512da3652c6b632bb20b33d2fd", "skills"),
    Repository("dcg", "Dicklesworthstone/destructive_command_guard",
               "bbeecbba5064f4e5936cd8746584b07272c338d3", "."),
)
BANDS = (
    ("0-255", 0, 256),
    ("256-511", 256, 512),
    ("512-1023", 512, 1024),
    ("1024-1228", 1024, 1229),
    ("1229-1535", 1229, 1536),
    ("1536", 1536, 1537),
    ("over_1536", 1537, None),
)
METRIC_FIELDS = ("bytes_utf8", "chars", "lines", "tokens")
MEASURES = ("metadata", "listing_metadata", "body")
CAP = 1536
FRONTMATTER = re.compile(r"(?m)^---\s*\n")


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def lengths(text, encoding):
    return dict(zip(METRIC_FIELDS, (
        len(text.encode("utf-8")),
        len(text),
        len(text.splitlines()),
        len(encoding.encode_ordinary(text)),
    )))


def read_skill(repo, path, encoding):
    text = (repo / path).read_text(encoding="utf-8-sig")
    sections = FRONTMATTER.split(text, maxsplit=2)
    if len(sections) != 3 or sections[0]:
        raise ValueError(f"{repo.name}/{path}: expected YAML frontmatter")
    fields = yaml.safe_load(sections[1])
    if not isinstance(fields, dict):
        raise ValueError(f"{repo.name}/{path}: expected a frontmatter mapping")
    name = fields.get("name")
    description = fields.get("description")
    when = fields.get("when_to_use", "")
    if not all(isinstance(value, str) for value in (name, description, when)):
        raise ValueError(f"{repo.name}/{path}: expected text discovery fields")
    combined = " ".join(part for part in (description, when) if part)
    return {
        "path": path,
        "name": name,
        "description": lengths(description, encoding),
        "when_to_use": lengths(when, encoding),
        "combined_chars": len(combined),
        "metadata": lengths(name + "\n" + description, encoding),
        "listing_metadata": lengths(name + "\n" + combined, encoding),
        "body": lengths(sections[2], encoding),
    }


def distribution(values):
    return {
        label: sum(value >= start and (end is None or value < end) for value in values)
        for label, start, end in BANDS
    }


def summarize(rows):
    descriptions = [row["description"]["chars"] for row in rows]
    combined = [row["combined_chars"] for row in rows]
    longest = sorted(rows, key=lambda row: (-row["combined_chars"], row["path"]))[:4]
    return {
        "skills": len(rows),
        "with_when_to_use": sum(bool(row["when_to_use"]["chars"]) for row in rows),
        "description_distribution": distribution(descriptions),
        "combined_distribution": distribution(combined),
        "chars_beyond_cap": sum(max(0, value - CAP) for value in combined),
        **{measure: {
            metric: sum(row[measure][metric] for row in rows)
            for metric in METRIC_FIELDS
        } for measure in MEASURES},
        "longest": [{
            "name": row["name"],
            "path": row["path"],
            "description_chars": row["description"]["chars"],
            "when_to_use_chars": row["when_to_use"]["chars"],
            "combined_chars": row["combined_chars"],
        } for row in longest],
    }


def scan(root, spec, encoding):
    repo = root / spec.directory
    revision = git(repo, "rev-parse", "HEAD").decode().strip()
    if revision != spec.revision:
        raise ValueError(f"{spec.directory}: expected {spec.revision}, got {revision}")
    if git(repo, "status", "--porcelain", "--untracked-files=no").strip():
        raise ValueError(f"{spec.directory}: tracked files have local changes")
    tracked = git(repo, "ls-files", "-z", "--", "*SKILL.md").decode("utf-8")
    paths = sorted(path for path in tracked.split("\0") if path)
    rows = [read_skill(repo, path, encoding) for path in paths]

    def is_primary(row):
        path = PurePosixPath(row["path"])
        if spec.skill_root == ".":
            return path == PurePosixPath("SKILL.md")
        return path.parent.parent == PurePosixPath(spec.skill_root)

    primary = [row for row in rows if is_primary(row)]
    if not primary:
        raise ValueError(f"{spec.directory}: no skills in {spec.skill_root}")
    return {"primary": primary, "all_tracked": rows}


def audit(root):
    encoder = tiktoken.get_encoding("o200k_base")
    inventories = [(spec, scan(root, spec, encoder)) for spec in REPOSITORIES]
    scopes = ("primary", "all_tracked")
    totals = {}
    collisions = {}
    for scope in scopes:
        rows = [
            {**row, "path": f"{spec.directory}/{row['path']}"}
            for spec, inventory in inventories for row in inventory[scope]
        ]
        totals[scope] = summarize(rows)
        owners = defaultdict(set)
        for spec, inventory in inventories:
            for row in inventory[scope]:
                owners[row["name"]].add(spec.slug)
        collisions[scope] = {
            name: sorted(repos) for name, repos in sorted(owners.items()) if len(repos) > 1
        }
    frontend = next(
        {"repository": spec.slug, "revision": spec.revision, **row}
        for spec, inventory in inventories if spec.directory == "anthropic-skills"
        for row in inventory["primary"] if row["name"] == "frontend-design"
    )
    return {
        "encoding": encoder.name,
        "default_description_cap_chars": CAP,
        "near_cap_threshold_chars": 1229,
        "repos": [{
            "repo": spec.slug, "commit": spec.revision, "primary_root": spec.skill_root,
            **{scope: summarize(inventory[scope]) for scope in scopes},
        } for spec, inventory in inventories],
        "totals": totals,
        "exact_name_collisions": collisions,
        "anthropic_frontend_design": frontend,
    }


def write_csv(path, report):
    band_columns = [(field, label) for field in ("description", "combined") for label, _, _ in BANDS]
    metric_columns = [(measure, metric) for measure in MEASURES for metric in METRIC_FIELDS]
    with path.open("w", encoding="utf-8", newline="") as output:
        rows = csv.writer(output, lineterminator="\n")
        rows.writerow([
            "repo", "commit", "scope", "skills", "with_when_to_use", "chars_beyond_cap",
            *(f"{measure}_{metric}" for measure, metric in metric_columns),
            *(f"{field}_{label}" for field, label in band_columns),
            "longest_name", "longest_combined_chars",
        ])
        inventories = [*report["repos"], {"repo": "TOTAL", "commit": "", **report["totals"]}]
        for repo in inventories:
            for scope in ("primary", "all_tracked"):
                row = repo[scope]
                rows.writerow([
                    repo["repo"], repo["commit"], scope, row["skills"], row["with_when_to_use"],
                    row["chars_beyond_cap"],
                    *(row[measure][metric] for measure, metric in metric_columns),
                    *(row[f"{field}_distribution"][label] for field, label in band_columns),
                    row["longest"][0]["name"], row["longest"][0]["combined_chars"],
                ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo_root", type=Path, help="Parent of the seven pinned checkouts")
    parser.add_argument("--json-out", type=Path, help="Write JSON here instead of stdout")
    parser.add_argument("--csv-out", type=Path, help="Write CSV aggregate rows here")
    args = parser.parse_args()
    report = audit(args.repo_root)
    output = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.json_out:
        args.json_out.write_text(output, encoding="utf-8", newline="\n")
    else:
        print(output, end="")
    if args.csv_out:
        write_csv(args.csv_out, report)


if __name__ == "__main__":
    main()
