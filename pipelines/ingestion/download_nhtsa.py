"""Checksum-verified streaming downloader for NHTSA ODI flat files.

Features:
- Checks HTTP `Last-Modified` / `ETag` against a local `manifest.json` to skip unchanged downloads.
- Computes SHA-256 while streaming to disk so downstream incremental jobs know whether data changed.
- Retries transient network errors with exponential backoff via `tenacity`.

Usage:
    uv run python -m pipelines.ingestion.download_nhtsa --scope quick
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
from rich.console import Console
from rich.table import Table
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from pipelines.ingestion.schemas import NHTSA_ASSETS, SCOPE_ASSETS, NhtsaAsset

console = Console()
DEFAULT_RAW_DIR = Path("data/raw/nhtsa")


def load_manifest(manifest_path: Path) -> dict[str, dict[str, str | int]]:
    if not manifest_path.exists():
        return {}
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def save_manifest(manifest_path: Path, manifest: dict[str, dict[str, str | int]]) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")


@retry(
    retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True,
)
def fetch_remote_headers(client: httpx.Client, url: str) -> dict[str, str]:
    response = client.head(url, follow_redirects=True)
    response.raise_for_status()
    return {
        "last_modified": response.headers.get("last-modified", ""),
        "etag": response.headers.get("etag", ""),
        "content_length": response.headers.get("content-length", ""),
    }


@retry(
    retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=15),
    reraise=True,
)
def stream_download(client: httpx.Client, asset: NhtsaAsset, dest_path: Path) -> tuple[str, int]:
    """Download an asset atomically via a `.part` temp file and return (sha256, byte_size)."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = dest_path.with_suffix(dest_path.suffix + ".part")
    hasher = hashlib.sha256()
    total_bytes = 0

    with client.stream("GET", asset.url, follow_redirects=True) as response:
        response.raise_for_status()
        with temp_path.open("wb") as fh:
            for chunk in response.iter_bytes(chunk_size=1024 * 256):
                fh.write(chunk)
                hasher.update(chunk)
                total_bytes += len(chunk)

    temp_path.replace(dest_path)
    return hasher.hexdigest(), total_bytes


def download_scope(scope: str, raw_dir: Path = DEFAULT_RAW_DIR, force: bool = False) -> None:
    if scope not in SCOPE_ASSETS:
        raise ValueError(f"Unknown scope {scope!r}; choose from {list(SCOPE_ASSETS)}")

    manifest_path = raw_dir / "manifest.json"
    manifest = load_manifest(manifest_path)

    table = Table(title=f"NHTSA Download Summary (scope={scope})")
    table.add_column("Asset")
    table.add_column("Status")
    table.add_column("Size (MB)", justify="right")
    table.add_column("SHA-256 (prefix)")
    table.add_column("Last-Modified")

    headers = {"User-Agent": "AutoGuard-DataPipeline/0.1 (learning-portfolio)"}
    with httpx.Client(timeout=httpx.Timeout(60.0, read=180.0), headers=headers) as client:
        for asset_key in SCOPE_ASSETS[scope]:
            asset = NHTSA_ASSETS[asset_key]
            dest_path = raw_dir / asset.filename
            remote_meta = fetch_remote_headers(client, asset.url)
            prev = manifest.get(asset.key, {})

            unchanged = (
                not force
                and dest_path.exists()
                and remote_meta["last_modified"]
                and prev.get("last_modified") == remote_meta["last_modified"]
            )
            if unchanged:
                size_mb = int(prev.get("bytes", 0)) / (1024 * 1024)
                table.add_row(
                    asset.key,
                    "[green]SKIPPED (unchanged)[/green]",
                    f"{size_mb:.2f}",
                    str(prev.get("sha256", ""))[:12],
                    remote_meta["last_modified"],
                )
                continue

            console.print(f"[cyan]Downloading {asset.filename}...[/cyan]")
            sha256, total_bytes = stream_download(client, asset, dest_path)
            manifest[asset.key] = {
                "filename": asset.filename,
                "url": asset.url,
                "dataset_type": asset.dataset_type,
                "sha256": sha256,
                "bytes": total_bytes,
                "last_modified": remote_meta["last_modified"],
                "etag": remote_meta["etag"],
                "downloaded_at_utc": datetime.now(UTC).isoformat(),
            }
            save_manifest(manifest_path, manifest)
            table.add_row(
                asset.key,
                "[bold blue]DOWNLOADED[/bold blue]",
                f"{total_bytes / (1024 * 1024):.2f}",
                sha256[:12],
                remote_meta["last_modified"],
            )

    console.print(table)
    console.print(f"Manifest saved to: [bold]{manifest_path}[/bold]")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download NHTSA ODI flat files with checksums.")
    parser.add_argument(
        "--scope",
        choices=list(SCOPE_ASSETS),
        default="quick",
        help="quick=2025-2026 (~48MB), mvp=2020-2026, full=1995-2026",
    )
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download even if Last-Modified matches.",
    )
    args = parser.parse_args()
    download_scope(scope=args.scope, raw_dir=args.raw_dir, force=args.force)


if __name__ == "__main__":
    main()
