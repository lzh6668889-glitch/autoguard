"""Polars-based data quality profiler for real NHTSA flat files.

Reads downloaded ZIP archives directly, validates column contracts against official NHTSA layouts,
measures real dirty-data anomalies (ODINO grain duplication, YEARTXT=9999, extreme MILES,
inverted dates, PII occurrences), and writes a report to `docs/nhtsa_data_quality_report.md`.

Usage:
    uv run python -m pipelines.ingestion.profile_nhtsa --scope quick
"""

from __future__ import annotations

import argparse
import io
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
from rich.console import Console

from pipelines.ingestion.schemas import (
    NHTSA_ASSETS,
    SCOPE_ASSETS,
    get_expected_columns,
    redact_narrative_pii,
)

console = Console()
DEFAULT_RAW_DIR = Path("data/raw/nhtsa")
DEFAULT_REPORT_PATH = Path("docs/nhtsa_data_quality_report.md")


def read_nhtsa_zip(zip_path: Path, dataset_type: str) -> tuple[pl.DataFrame, float]:
    """Read a headerless tab-delimited NHTSA zip file into Polars with schema validation.

    Important ETL note:
    We set `quote_char=None` because NHTSA narratives frequently contain unescaped double-quotes
    (e.g., `18" tire`) that would otherwise break standard CSV parsers across multiple lines.
    """
    expected_cols = get_expected_columns(dataset_type)
    t0 = time.perf_counter()

    with zipfile.ZipFile(zip_path, "r") as zf:
        txt_members = [name for name in zf.namelist() if name.lower().endswith(".txt")]
        if not txt_members:
            raise FileNotFoundError(f"No .txt flat file found inside {zip_path}")
        raw_bytes = zf.read(txt_members[0])

    # Inspect actual tab-separated column count on the first line before loading full frame
    first_line = raw_bytes.split(b"\n", 1)[0].rstrip(b"\r").decode("utf-8", errors="replace")
    observed_col_count = len(first_line.split("\t"))
    if observed_col_count != len(expected_cols):
        raise ValueError(
            f"Schema drift detected in {zip_path.name}! "
            f"Expected {len(expected_cols)} columns for {dataset_type!r}, "
            f"but observed {observed_col_count} columns on line 1."
        )

    df = pl.read_csv(
        io.BytesIO(raw_bytes),
        separator="\t",
        has_header=False,
        new_columns=list(expected_cols),
        quote_char=None,
        infer_schema_length=0,  # Keep raw strings intact during profiling & quarantine detection
        encoding="utf8-lossy",
        ignore_errors=False,
        truncate_ragged_lines=True,
    )
    elapsed = time.perf_counter() - t0
    return df, elapsed


def profile_complaints(df: pl.DataFrame) -> dict[str, int | float]:
    total_rows = df.height
    distinct_odino = df.select(pl.col("ODINO").n_unique()).item()
    multi_comp_rows = total_rows - distinct_odino

    year_9999 = df.filter(pl.col("YEARTXT").str.strip_chars() == "9999").height
    miles_num = pl.col("MILES").str.strip_chars().cast(pl.Int64, strict=False)
    extreme_miles = df.filter((miles_num < 0) | (miles_num > 500_000)).height

    fail_gt_ldate = df.filter(
        (pl.col("FAILDATE").str.len_chars() == 8)
        & (pl.col("LDATE").str.len_chars() == 8)
        & (pl.col("FAILDATE") > pl.col("LDATE"))
    ).height

    empty_cdescr = df.filter(
        pl.col("CDESCR").is_null() | (pl.col("CDESCR").str.strip_chars() == "")
    ).height
    non_empty_operator = df.filter(
        pl.col("VEHICLE_OPERATOR").is_not_null()
        & (pl.col("VEHICLE_OPERATOR").str.strip_chars() != "")
    ).height
    crash_rows = df.filter(pl.col("CRASH") == "Y").height
    fire_rows = df.filter(pl.col("FIRE") == "Y").height

    # Sample up to 20,000 narratives to measure embedded PII prevalence quickly
    sample_n = min(total_rows, 20_000)
    sample_texts = df.select("CDESCR").head(sample_n).to_series().to_list()
    pii_hits = {"email": 0, "phone": 0, "vin": 0}
    for text in sample_texts:
        _, counts = redact_narrative_pii(text)
        for k, v in counts.items():
            if v > 0:
                pii_hits[k] += 1

    return {
        "total_rows": total_rows,
        "distinct_odino": distinct_odino,
        "multi_component_extra_rows": multi_comp_rows,
        "multi_component_ratio_pct": round(100.0 * multi_comp_rows / max(total_rows, 1), 2),
        "year_9999_rows": year_9999,
        "extreme_miles_rows": extreme_miles,
        "faildate_after_ldate_rows": fail_gt_ldate,
        "empty_narrative_rows": empty_cdescr,
        "vehicle_operator_pii_rows": non_empty_operator,
        "crash_rows": crash_rows,
        "fire_rows": fire_rows,
        "pii_sample_size": sample_n,
        "pii_sample_emails": pii_hits["email"],
        "pii_sample_phones": pii_hits["phone"],
        "pii_sample_vins": pii_hits["vin"],
    }


def generate_report(
    scope: str, raw_dir: Path = DEFAULT_RAW_DIR, report_path: Path = DEFAULT_REPORT_PATH
) -> None:
    cmpl_frames: list[pl.DataFrame] = []
    rcl_df: pl.DataFrame | None = None
    inv_df: pl.DataFrame | None = None
    timings: list[tuple[str, int, int, float]] = []

    for asset_key in SCOPE_ASSETS[scope]:
        asset = NHTSA_ASSETS[asset_key]
        zip_path = raw_dir / asset.filename
        if not zip_path.exists():
            raise FileNotFoundError(
                f"Missing {zip_path}. Run `uv run python -m pipelines.ingestion.download_nhtsa "
                f"--scope {scope}` first."
            )
        console.print(f"[cyan]Reading & validating {asset.filename}...[/cyan]")
        df, elapsed = read_nhtsa_zip(zip_path, asset.dataset_type)
        timings.append((asset.filename, df.height, df.width, elapsed))
        if asset.dataset_type == "cmpl":
            cmpl_frames.append(df)
        elif asset.dataset_type == "rcl":
            rcl_df = df
        elif asset.dataset_type == "inv":
            inv_df = df

    cmpl_all = pl.concat(cmpl_frames, how="vertical")
    stats = profile_complaints(cmpl_all)

    top_makes = (
        cmpl_all.group_by("MAKETXT")
        .len()
        .sort("len", descending=True)
        .head(10)
        .to_dicts()
    )
    top_components = (
        cmpl_all.group_by("COMPDESC")
        .len()
        .sort("len", descending=True)
        .head(10)
        .to_dicts()
    )

    lines = [
        "# NHTSA Real Data Quality Profiling Report (Phase 0)",
        "",
        f"- **Generated (UTC)**: `{datetime.now(UTC).isoformat()}`",
        f"- **Scope**: `{scope}`",
        "",
        "## 1. Schema Validation & Polars Parse Performance",
        "",
        "| File | Rows | Verified Columns | Polars Parse Time (s) |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for fname, rows, cols, sec in timings:
        lines.append(f"| `{fname}` | {rows:,} | {cols} | {sec:.2f} |")

    sample_n = stats["pii_sample_size"]
    pii_summary = (
        f"Emails: {stats['pii_sample_emails']}, "
        f"Phones: {stats['pii_sample_phones']}, "
        f"17-char VINs: {stats['pii_sample_vins']}"
    )
    quality_rows = [
        (
            "Total Raw Complaint Rows",
            f"{stats['total_rows']:,}",
            "Raw grain is `(ODINO, Component)`",
        ),
        (
            "Distinct `ODINO` Cases",
            f"{stats['distinct_odino']:,}",
            "True incident grain for `fct_complaint_case`",
        ),
        (
            "Multi-Component Extra Rows",
            f"{stats['multi_component_extra_rows']:,} ({stats['multi_component_ratio_pct']}%)",
            "Naive `SUM(INJURED)` or `COUNT(*)` double-counts!",
        ),
        (
            "Unknown Model Year (`YEARTXT = 9999`)",
            f"{stats['year_9999_rows']:,}",
            "Route to `quarantine` or null-flag in `stg`",
        ),
        (
            "Extreme Mileage (`< 0` or `> 500,000`)",
            f"{stats['extreme_miles_rows']:,}",
            "Quarantine/flag before Weibull mileage analysis",
        ),
        (
            "Inverted Dates (`FAILDATE > LDATE`)",
            f"{stats['faildate_after_ldate_rows']:,}",
            "Route to `quarantine_complaints` for audit",
        ),
        (
            "Empty Narrative (`CDESCR`)",
            f"{stats['empty_narrative_rows']:,}",
            "Skip during AI vector indexing",
        ),
        (
            "Populated `VEHICLE_OPERATOR` (Field #51 PII)",
            f"{stats['vehicle_operator_pii_rows']:,}",
            "Strip column before staging & AI indexing",
        ),
        (
            "Crash Flag (`CRASH = Y`)",
            f"{stats['crash_rows']:,}",
            "High-severity cohort for priority RAG indexing",
        ),
        (
            "Fire Flag (`FIRE = Y`)",
            f"{stats['fire_rows']:,}",
            "High-severity cohort for priority RAG indexing",
        ),
        (
            f"Narrative Embedded PII (first {sample_n:,} rows)",
            pii_summary,
            "Deterministic regex PII scrubber required prior to embedding",
        ),
    ]
    lines += [
        "",
        "## 2. Complaints Data Quality & Grain Hazards",
        "",
        "| Metric | Observed Value | Engineering Implication |",
        "| :--- | ---: | :--- |",
        *[f"| {metric} | {val} | {note} |" for metric, val, note in quality_rows],
    ]

    if rcl_df is not None and inv_df is not None:
        distinct_campno = rcl_df.select(pl.col("CAMPNO").n_unique()).item()
        dnd_rows = rcl_df.filter(
            pl.col("DO_NOT_DRIVE").str.strip_chars().str.to_uppercase() == "Y"
        ).height
        park_rows = rcl_df.filter(
            pl.col("PARK_OUTSIDE").str.strip_chars().str.to_uppercase() == "Y"
        ).height
        lines += [
            "",
            "## 3. Recalls & Investigations Summary",
            "",
            (
                f"- **Recalls (`FLAT_RCL_POST_2010`)**: {rcl_df.height:,} vehicle-component rows "
                f"across **{distinct_campno:,} distinct `CAMPNO` recall campaigns** "
                f"(`DO_NOT_DRIVE=Y`: {dnd_rows:,}, `PARK_OUTSIDE=Y`: {park_rows:,})."
            ),
            f"- **Investigations (`FLAT_INV`)**: {inv_df.height:,} ODI investigation records.",
        ]

    lines += [
        "",
        "## 4. Top 10 Vehicle Makes (Raw Strings)",
        "",
        "| Make (`MAKETXT`) | Complaint Rows |",
        "| :--- | ---: |",
    ]
    for row in top_makes:
        lines.append(f"| `{row['MAKETXT']}` | {row['len']:,} |")

    lines += [
        "",
        "## 5. Top 10 Components (`COMPDESC`)",
        "",
        "| Component | Complaint Rows |",
        "| :--- | ---: |",
    ]
    for row in top_components:
        lines.append(f"| `{row['COMPDESC']}` | {row['len']:,} |")

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    console.print(f"[bold green]Data quality report written to {report_path}[/bold green]")


def main() -> None:
    parser = argparse.ArgumentParser(description="Profile downloaded NHTSA flat files with Polars.")
    parser.add_argument("--scope", choices=list(SCOPE_ASSETS), default="quick")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--report-path", type=Path, default=DEFAULT_REPORT_PATH)
    args = parser.parse_args()
    generate_report(scope=args.scope, raw_dir=args.raw_dir, report_path=args.report_path)


if __name__ == "__main__":
    main()
