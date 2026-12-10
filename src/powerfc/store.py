"""Where the live system keeps its files.

Local mode (default): a folder (POWERFC_STORE, default <repo>/data/store).
Cloud mode: a Google Cloud Storage bucket (POWERFC_BUCKET). Forecasts and scores are written once
and never overwritten; in the cloud each such file also gets a temporary hold, so it cannot be changed
or deleted unless the hold is first released (an action recorded in the project's audit log).
Optionally, rows are also loaded into BigQuery (POWERFC_BQ_DATASET) for querying.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import data


class Store:
    def __init__(self) -> None:
        # POWERFC_PREFIX (e.g. "test/") keeps test runs apart from the live record
        self.prefix = os.environ.get("POWERFC_PREFIX", "")
        self.bucket_name = os.environ.get("POWERFC_BUCKET")
        self.dataset = os.environ.get("POWERFC_BQ_DATASET")
        if self.bucket_name:
            from google.cloud import storage
            self.bucket = storage.Client().bucket(self.bucket_name)
        else:
            self.root = Path(os.environ.get("POWERFC_STORE", data.ROOT / "data" / "store"))
            self.root.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ files
    def exists(self, path: str) -> bool:
        path = self.prefix + path
        if self.bucket_name:
            return self.bucket.blob(path).exists()
        return (self.root / path).exists()

    def write_bytes(self, path: str, content: bytes, once: bool = False,
                    content_type: str = "application/octet-stream") -> None:
        """Write a file. With once=True, refuse to replace an existing file."""
        path = self.prefix + path
        if self.bucket_name:
            blob = self.bucket.blob(path)
            if once:
                # if_generation_match=0: succeeds only if the object does not exist yet;
                # the temporary hold then blocks any change or deletion of the file
                blob.upload_from_string(content, content_type=content_type, if_generation_match=0)
                blob.temporary_hold = True
                blob.patch()
            else:
                blob.upload_from_string(content, content_type=content_type)
            return
        target = self.root / path
        if once and target.exists():
            raise FileExistsError(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    def write_json(self, path: str, obj, once: bool = False) -> None:
        self.write_bytes(path, json.dumps(obj, indent=1, default=str).encode(), once,
                         "application/json")

    def read_bytes(self, path: str) -> bytes:
        path = self.prefix + path
        if self.bucket_name:
            return self.bucket.blob(path).download_as_bytes()
        return (self.root / path).read_bytes()

    def read_json(self, path: str):
        return json.loads(self.read_bytes(path))

    def list(self, prefix: str) -> list[str]:
        """Paths under `prefix`, relative to the store (without POWERFC_PREFIX)."""
        full = self.prefix + prefix
        if self.bucket_name:
            names = [b.name for b in self.bucket.list_blobs(prefix=full)]
        else:
            base = self.root / full
            names = [] if not base.exists() else [
                str(p.relative_to(self.root)).replace("\\", "/")
                for p in base.rglob("*") if p.is_file()]
        return sorted(n[len(self.prefix):] for n in names)

    # ------------------------------------------------------------ BigQuery
    def load_rows(self, table: str, rows: list[dict]) -> None:
        """Append rows to a BigQuery table with a load job (free, unlike streaming inserts)."""
        if not (self.bucket_name and self.dataset and rows) or self.prefix:
            return
        from google.cloud import bigquery
        client = bigquery.Client()
        job_config = bigquery.LoadJobConfig(
            write_disposition="WRITE_APPEND", autodetect=True,
            source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON)
        clean = [json.loads(json.dumps(r, default=str)) for r in rows]
        try:
            client.load_table_from_json(clean, f"{client.project}.{self.dataset}.{table}",
                                        job_config=job_config).result()
        except Exception as e:  # BigQuery is a copy for querying; the files stay the record
            print(f"warning: BigQuery load into {table} failed: {e}")
