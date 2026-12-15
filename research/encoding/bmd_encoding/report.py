"""Render an across_subjects.json as a Markdown table, and optionally write it into the README.

    bmd-across-table results/text/across_subjects.json
    bmd-across-table results/text/across_subjects.json results/labels/across_subjects.json --readme README.md

With --readme, each table replaces the text between
    <!-- across-table:<feature_set>:start --> and <!-- across-table:<feature_set>:end -->
so the README numbers always come from the JSON, never from hand-typing.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def _fmt(v: float | None, nd: int = 3) -> str:
    return "n/a" if v is None else f"{v:+.{nd}f}" if v < 0 else f"{v:.{nd}f}"


def render(result: dict) -> str:
    """Markdown block: one row per subject, then the cross-subject statistic and the gate verdict."""
    fs = result["feature_set"]
    stat = result.get("network_rank_spearman") or {}
    per_rho = stat.get("per_subject_mean_rho", {})
    lines = [
        f"**`{fs}` features, subjects {', '.join(str(s) for s in result['subjects'])}**",
        "",
        "| Subject | Mean r (reliable) | Worst \\|null\\| r | Own checks | Mean rho with others |",
        "|---|---|---|---|---|",
    ]
    for s in result["subjects"]:
        row = result["per_subject"].get(str(s), {"ok": False, "error": "missing"})
        if not row.get("ok"):
            lines.append(f"| sub-{s:02d} | error: {row.get('error', '?')} | | fail | |")
            continue
        failed = [k for k, v in row["checks"].items() if k != "all_pass" and not v]
        verdict = "pass" if row["checks_pass"] else "fail (" + ", ".join(failed) + ")"
        rho = per_rho.get(str(s))
        lines.append(f"| sub-{s:02d} | {_fmt(row['mean_r_reliable'])} | {_fmt(row.get('worst_abs_null'))} "
                     f"| {verdict} | {_fmt(rho, 2) if rho is not None else 'n/a'} |")
    lines.append("")
    if "mean_pairwise_rho" in stat:
        lines += [
            f"- Mean pairwise Spearman rho of the network order: **{stat['mean_pairwise_rho']:.3f}** "
            f"(min pair {stat['min_pairwise_rho']:+.3f}; permutation p = {stat['perm_p']:.4f}, "
            f"null 95th percentile {stat['perm_null_p95']:+.3f}, {stat['n_perm']} permutations)",
            "- Consensus order: " + " > ".join(stat["consensus_order"]),
        ]
    else:
        lines.append(f"- Cross-subject statistic not computed: {stat.get('error', 'unknown')}")
    crit = result["criteria"]
    lines.append("- Gate criteria: " + ", ".join(f"{k} {'yes' if v else 'NO'}" for k, v in crit.items()))
    lines.append(f"- **A3 gate (`{fs}`): {'PASS' if result['pass'] else 'FAIL'}**")
    return "\n".join(lines)


def write_into_readme(readme: Path, feature_set: str, block: str) -> None:
    text = readme.read_text()
    start, end = f"<!-- across-table:{feature_set}:start -->", f"<!-- across-table:{feature_set}:end -->"
    pat = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if not pat.search(text):
        raise SystemExit(f"{readme}: markers for {feature_set!r} not found ({start} ... {end})")
    readme.write_text(pat.sub(lambda _: f"{start}\n{block}\n{end}", text, count=1))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("json", type=Path, nargs="+", help="across_subjects.json file(s)")
    p.add_argument("--readme", type=Path, default=None, help="write each table between its README markers")
    args = p.parse_args(argv)
    for path in args.json:
        result = json.loads(path.read_text())
        block = render(result)
        if args.readme:
            write_into_readme(args.readme, result["feature_set"], block)
            print(f"{args.readme}: wrote {result['feature_set']} table from {path}")
        else:
            print(block + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
