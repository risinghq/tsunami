import gzip
import json
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any

import urllib3
from minio import Minio as S3Client
from minio.commonconfig import CopySource
from minio.error import MinioException as S3ClientError
from minio.error import S3Error
from minio.helpers import DictType

from api.core.errors import TransientInfraError
from api.core.settings import (
    OUTPUT_URL_TTL,
    S3_ACCESS_KEY,
    S3_BUCKET,
    S3_ENDPOINT,
    S3_REGION,
    S3_SECRET_KEY,
    S3_SECURE,
)
from tsdhn.engine import SimulationOutputs

__all__ = [
    "FORECASTS",
    "FORECAST_INDEX",
    "QUAKES",
    "QUAKE_INDEX",
    "OutputStore",
    "content_encoding",
    "forecast_key",
    "output_store",
    "quake_key",
]

_UNREACHABLE = (S3ClientError, urllib3.exceptions.HTTPError, OSError)

# Quake maps and event forecasts never expire: retention only deletes under
# `simulations/`.
_SIGNING_WINDOW = timedelta(hours=1)

QUAKES = "quakes"
QUAKE_INDEX = f"{QUAKES}/index.json"
FORECASTS = "forecasts"
FORECAST_INDEX = f"{FORECASTS}/index.json"


class OutputStore:
    def __init__(self) -> None:
        self.bucket = S3_BUCKET
        self.endpoint = S3_ENDPOINT
        self._client = S3Client(
            S3_ENDPOINT,
            access_key=S3_ACCESS_KEY,
            secret_key=S3_SECRET_KEY,
            secure=S3_SECURE,
            # A fixed region makes presigning local arithmetic. Without one the
            # client asks the endpoint for the bucket region first.
            region=S3_REGION,
            http_client=urllib3.PoolManager(
                timeout=urllib3.Timeout(connect=2.0, read=2.0),
                retries=False,
            ),
        )

    def _bucket_exists(self) -> bool:
        """Treat a bucket-lookup refusal as proof that the bucket is usable."""
        try:
            return self._client.bucket_exists(self.bucket)
        except S3Error as e:
            if e.code == "AccessDenied":
                return True
            raise

    def is_connected(self) -> bool:
        try:
            self._bucket_exists()
            return True
        except _UNREACHABLE:
            return False

    def ensure_bucket(self) -> None:
        try:
            if not self._bucket_exists():
                self._client.make_bucket(self.bucket)
        except _UNREACHABLE as e:
            raise TransientInfraError(
                f"output bucket {self.bucket} at {self.endpoint} is not ready: {e}"
            ) from e

    def upload_simulation_result(
        self,
        *,
        simulation_id: str,
        compute_job_id: str,
        outputs: SimulationOutputs,
        metadata: dict[str, Any],
    ) -> tuple[str, str]:
        prefix = f"simulations/{simulation_id}"
        metadata_key = f"{prefix}/metadata.json"

        try:
            self.ensure_bucket()

            for output in outputs.files:
                self._put_file(
                    f"{prefix}/outputs/{output.path.name}",
                    output.path,
                    output.content_type,
                    metadata={
                        "simulation-id": simulation_id,
                        "compute-job-id": compute_job_id,
                        "output-name": output.name,
                    },
                )

            self._put_json(metadata_key, metadata)
        except _UNREACHABLE as e:
            raise TransientInfraError("output upload failed") from e

        return self.bucket, metadata_key

    def _put_file(
        self,
        key: str,
        path: Path,
        content_type: str,
        metadata: DictType | None = None,
    ) -> None:
        """Store one file, gzipped when `content_encoding` says so."""
        if content_encoding(content_type) is None:
            self._client.fput_object(
                bucket_name=self.bucket,
                object_name=key,
                file_path=str(path),
                content_type=content_type,
                metadata=metadata,
            )
            return
        payload = gzip.compress(path.read_bytes(), compresslevel=6)
        self._client.put_object(
            bucket_name=self.bucket,
            object_name=key,
            data=BytesIO(payload),
            length=len(payload),
            content_type=content_type,
            metadata={**(metadata or {}), "Content-Encoding": "gzip"},
        )

    def presigned_upload_url(self, object_name: str, *, ttl: timedelta) -> str:
        """Return a URL a remote worker can PUT one output file to."""
        try:
            return self._client.presigned_put_object(
                bucket_name=self.bucket, object_name=object_name, expires=ttl
            )
        except _UNREACHABLE as e:
            raise TransientInfraError("presigning upload URL failed") from e

    def missing_objects(self, object_names: list[str]) -> list[str]:
        """Return the names in `object_names` that the bucket does not hold."""
        missing = []
        try:
            for name in object_names:
                try:
                    self._client.stat_object(self.bucket, name)
                except S3Error as e:
                    # A HEAD response has no body, so minio names every 404
                    # on an object `NoSuchKey`.
                    if e.code != "NoSuchKey":
                        raise
                    missing.append(name)
        except _UNREACHABLE as e:
            raise TransientInfraError("checking uploaded outputs failed") from e
        return missing

    def put_manifest(
        self, simulation_id: str, metadata: dict[str, Any]
    ) -> tuple[str, str]:
        """Store a completed job's `metadata.json` and return where it is."""
        metadata_key = f"simulations/{simulation_id}/metadata.json"
        try:
            self._put_json(metadata_key, metadata)
        except _UNREACHABLE as e:
            raise TransientInfraError("storing the result manifest failed") from e
        return self.bucket, metadata_key

    def _put_json(self, key: str, data: dict[str, Any]) -> None:
        payload = json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode(
            "utf-8"
        )
        self._client.put_object(
            bucket_name=self.bucket,
            object_name=key,
            data=BytesIO(payload),
            length=len(payload),
            content_type="application/json",
        )

    def delete_simulation_outputs(self, simulation_id: str) -> int:
        """Delete every object stored for a simulation and return how many.

        Deleting nothing is not an error, so a pass that died between this call
        and its database write can repeat it.
        """
        prefix = f"simulations/{simulation_id}/"
        try:
            names = [
                obj.object_name
                for obj in self._client.list_objects(
                    self.bucket, prefix=prefix, recursive=True
                )
                if obj.object_name
            ]
            for name in names:
                self._client.remove_object(self.bucket, name)
        except _UNREACHABLE as e:
            raise TransientInfraError("deleting expired outputs failed") from e
        return len(names)

    def quakes(self) -> list[dict[str, Any]]:
        """Return the quake index, or an empty one before the first map."""
        return self._index(QUAKE_INDEX)

    def forecasts(self) -> list[dict[str, Any]]:
        """Return the forecast index, or an empty one before the first forecast."""
        return self._index(FORECAST_INDEX)

    def _index(self, key: str) -> list[dict[str, Any]]:
        try:
            response = self._client.get_object(self.bucket, key)
            try:
                index: list[dict[str, Any]] = json.loads(response.read())
            finally:
                response.close()
                response.release_conn()
        except S3Error as e:
            if e.code == "NoSuchKey":
                return []
            raise TransientInfraError(f"reading {key} failed") from e
        except _UNREACHABLE as e:
            raise TransientInfraError(f"reading {key} failed") from e
        return index

    def publish_quake(
        self, number: int, folder: Path, index: list[dict[str, Any]]
    ) -> None:
        """Upload a quake's map files, then the index that lists them.

        The index goes last, so it never names a file that is not there yet.
        """
        try:
            self.ensure_bucket()
            for path in sorted(folder.iterdir()):
                self._put_file(
                    quake_key(number, path.name), path, _content_type(path.name)
                )
            self._put_index(QUAKE_INDEX, index)
        except _UNREACHABLE as e:
            raise TransientInfraError("publishing the quake map failed") from e

    def copy_forecast(
        self, event: str, simulation_id: str, files: dict[str, str]
    ) -> None:
        """Copy a job's outputs to the event's forecast, which never expires.

        `files` maps each output name to its stored file name.
        """
        try:
            for name, filename in sorted(files.items()):
                self._client.copy_object(
                    self.bucket,
                    forecast_key(event, name),
                    CopySource(
                        self.bucket, f"simulations/{simulation_id}/outputs/{filename}"
                    ),
                )
        except _UNREACHABLE as e:
            raise TransientInfraError("copying the forecast failed") from e

    def publish_forecasts(self, index: list[dict[str, Any]]) -> None:
        try:
            self.ensure_bucket()
            self._put_index(FORECAST_INDEX, index)
        except _UNREACHABLE as e:
            raise TransientInfraError("publishing the forecast index failed") from e

    def _put_index(self, key: str, index: list[dict[str, Any]]) -> None:
        payload = json.dumps(index, separators=(",", ":")).encode("utf-8")
        self._client.put_object(
            bucket_name=self.bucket,
            object_name=key,
            data=BytesIO(payload),
            length=len(payload),
            content_type="application/json",
        )

    def presigned_url(
        self,
        object_name: str,
        *,
        filename: str,
        cache_control: str | None = None,
        now: datetime | None = None,
    ) -> str:
        """Return a short-lived URL for downloading an output file.

        The URL is signed as of the start of the hour, so every request in that
        hour gets the same URL and a browser can answer it from its cache. It
        still lives at least `OUTPUT_URL_TTL` from `now`. `cache_control`, when
        given, is the Cache-Control the store answers with.
        """
        signed_at = (now or datetime.now(UTC)).replace(
            minute=0, second=0, microsecond=0
        )
        response_headers: DictType = {
            "response-content-disposition": f'attachment; filename="{filename}"'
        }
        if cache_control is not None:
            response_headers["response-cache-control"] = cache_control
        try:
            return self._client.presigned_get_object(
                bucket_name=self.bucket,
                object_name=object_name,
                expires=_SIGNING_WINDOW + timedelta(seconds=OUTPUT_URL_TTL),
                request_date=signed_at,
                response_headers=response_headers,
            )
        except _UNREACHABLE as e:
            raise TransientInfraError("presigning output URL failed") from e


def quake_key(number: int, name: str) -> str:
    return f"{QUAKES}/{number}/{name}"


def forecast_key(event: str, name: str) -> str:
    return f"{FORECASTS}/{event}/{name}"


def content_encoding(content_type: str) -> str | None:
    """Return how an output of this type is stored: "gzip" or as it is.

    Grids, JSON and CSV shrink to a quarter or less; PDFs and images are
    compressed already. The object keeps a `Content-Encoding: gzip` header, so a
    browser unpacks it on download and a byte never crosses the wire twice.
    """
    if content_type.startswith("text/") or content_type in _COMPRESSIBLE:
        return "gzip"
    return None


_COMPRESSIBLE = frozenset(
    {"application/octet-stream", "application/json", "application/geo+json"}
)


def _content_type(name: str) -> str:
    if name.endswith(".geojson"):
        return "application/geo+json"
    if name.endswith(".json"):
        return "application/json"
    return "application/octet-stream"


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


output_store = OutputStore()
