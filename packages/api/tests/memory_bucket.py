"""An object store held in memory, for tests of what the API stores."""

import json
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx2
import urllib3
from minio.commonconfig import CopySource
from minio.error import S3Error


class Bucket:
    """An object store held in memory."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}
        self.content_encodings: dict[str, str] = {}
        # Set to make every presigned PUT fail, as a store that is down would.
        self.refuse_puts = False

    def bucket_exists(self, bucket_name: str) -> bool:
        return True

    def fput_object(
        self, *, bucket_name: str, object_name: str, file_path: str, **_: Any
    ) -> None:
        self.objects[object_name] = Path(file_path).read_bytes()

    def put_object(
        self,
        *,
        bucket_name: str,
        object_name: str,
        data: BytesIO,
        metadata: dict[str, str] | None = None,
        **_: Any,
    ) -> None:
        self.objects[object_name] = data.read()
        if metadata and "Content-Encoding" in metadata:
            self.content_encodings[object_name] = metadata["Content-Encoding"]

    def get_object(self, bucket_name: str, object_name: str) -> urllib3.HTTPResponse:
        self._require(object_name)
        return urllib3.HTTPResponse(
            body=BytesIO(self.objects[object_name]), preload_content=False
        )

    def stat_object(self, bucket_name: str, object_name: str) -> None:
        self._require(object_name)

    def presigned_put_object(
        self, *, bucket_name: str, object_name: str, expires: timedelta
    ) -> str:
        return f"https://storage.test/{bucket_name}/{object_name}?expires={expires}"

    def presigned_get_object(
        self, *, bucket_name: str, object_name: str, **_: Any
    ) -> str:
        return f"https://storage.test/{bucket_name}/{object_name}"

    def serve(self, request: httpx2.Request) -> httpx2.Response:
        """Answer a request to a presigned URL, as the object store would."""
        _bucket, object_name = request.url.path.lstrip("/").split("/", 1)
        if request.method == "GET":
            if object_name not in self.objects:
                return httpx2.Response(404)
            headers = {"Content-Type": self.content_types.get(object_name, "")}
            if object_name in self.content_encodings:
                headers["Content-Encoding"] = self.content_encodings[object_name]
            return httpx2.Response(
                200, content=self.objects[object_name], headers=headers
            )
        if request.method != "PUT":
            return httpx2.Response(405)
        if self.refuse_puts:
            return httpx2.Response(403)
        self.objects[object_name] = request.read()
        if "Content-Type" in request.headers:
            self.content_types[object_name] = request.headers["Content-Type"]
        if "Content-Encoding" in request.headers:
            self.content_encodings[object_name] = request.headers["Content-Encoding"]
        return httpx2.Response(200)

    def copy_object(
        self, bucket_name: str, object_name: str, source: CopySource
    ) -> None:
        self.objects[object_name] = self.objects[source.object_name]
        if source.object_name in self.content_encodings:
            self.content_encodings[object_name] = self.content_encodings[
                source.object_name
            ]

    def _require(self, object_name: str) -> None:
        if object_name not in self.objects:
            raise S3Error(
                urllib3.HTTPResponse(status=404),
                "NoSuchKey",
                "The specified key does not exist.",
                object_name,
                "request",
                "host",
            )

    def index(self, key: str) -> list[dict[str, Any]]:
        listed: list[dict[str, Any]] = json.loads(self.objects[key])
        return listed
