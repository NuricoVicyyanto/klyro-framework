from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
from abc import ABC, abstractmethod
from collections.abc import AsyncIterable, AsyncIterator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, cast
from urllib.parse import quote

import aiofiles

from klyro import Config
from klyro_infrastructure.config import StorageConfig, StorageDiskConfig
from klyro_infrastructure.exceptions import (
    PathSecurityError,
    StorageError,
    UploadTooLargeError,
)

__all__ = [
    "LocalStorage",
    "S3Storage",
    "StorageDriver",
    "StorageManager",
]


class StorageDriver(ABC):
    """Async storage driver contract."""

    def __init__(self, config: StorageDiskConfig) -> None:
        self.config = config
        self.upload_limit = config.upload_limit

    async def start(self) -> None:
        return None

    async def close(self) -> None:
        return None

    def _check_size(self, size: int) -> None:
        if size > self.upload_limit:
            raise UploadTooLargeError(f"Upload exceeds the {self.upload_limit}-byte limit")

    @abstractmethod
    async def put(
        self,
        key: str,
        content: bytes,
        *,
        content_type: str | None = None,
        overwrite: bool = True,
    ) -> None: ...

    @abstractmethod
    async def put_stream(
        self,
        key: str,
        stream: AsyncIterable[bytes],
        *,
        content_type: str | None = None,
        overwrite: bool = True,
    ) -> int: ...

    @abstractmethod
    async def get(self, key: str) -> bytes: ...

    @abstractmethod
    def stream(self, key: str, *, chunk_size: int = 64 * 1024) -> AsyncIterator[bytes]: ...

    @abstractmethod
    async def exists(self, key: str) -> bool: ...

    @abstractmethod
    async def delete(self, key: str) -> bool: ...

    @abstractmethod
    async def copy(self, source: str, destination: str) -> None: ...

    @abstractmethod
    async def size(self, key: str) -> int: ...

    @abstractmethod
    async def url(self, key: str, *, expires: int = 3600) -> str: ...

    async def health(self) -> bool:
        return True


class LocalStorage(StorageDriver):
    """Local filesystem storage confined to a configured root."""

    def __init__(self, config: StorageDiskConfig) -> None:
        super().__init__(config)
        self._root = Path(config.root).expanduser().resolve()

    async def start(self) -> None:
        try:
            await asyncio.to_thread(self._root.mkdir, parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError(f"Could not create local storage root: {exc}") from exc

    def _path(self, key: str) -> Path:
        if not isinstance(key, str) or not key or "\x00" in key:
            raise PathSecurityError("Storage keys must be non-empty strings")
        normalized = key.replace("\\", "/")
        if normalized.startswith("/") or ":" in normalized:
            raise PathSecurityError("Storage keys must be relative")
        parts = normalized.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            raise PathSecurityError("Storage keys cannot contain empty, '.', or '..' segments")
        candidate = (self._root / Path(*parts)).resolve()

        def normalized_path(value: Path) -> str:
            rendered = str(value)
            if rendered.startswith("\\\\?\\"):
                rendered = rendered[4:]
            return os.path.normcase(os.path.normpath(rendered))

        root_value = normalized_path(self._root)
        candidate_value = normalized_path(candidate)
        try:
            common = os.path.commonpath([root_value, candidate_value])
        except ValueError as exc:
            raise PathSecurityError("Storage key escapes the configured root") from exc
        if common != root_value:
            raise PathSecurityError("Storage key escapes the configured root")
        return candidate

    async def _write_stream(
        self,
        key: str,
        stream: AsyncIterable[bytes],
        *,
        overwrite: bool,
    ) -> int:
        target = self._path(key)
        if target.exists() and not overwrite:
            raise StorageError(f"Storage object already exists: {key}")
        await asyncio.to_thread(target.parent.mkdir, parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(prefix=f".{target.name}-", dir=target.parent)
        os.close(fd)
        temporary = Path(temporary_name)
        total = 0
        try:
            async with aiofiles.open(temporary, "wb") as handle:
                async for chunk in stream:
                    if not isinstance(chunk, bytes):
                        raise StorageError("Storage streams must yield bytes")
                    total += len(chunk)
                    self._check_size(total)
                    await handle.write(chunk)
            await asyncio.to_thread(os.replace, temporary, target)
        except Exception:
            await asyncio.to_thread(temporary.unlink, missing_ok=True)
            raise
        return total

    async def put(
        self,
        key: str,
        content: bytes,
        *,
        content_type: str | None = None,
        overwrite: bool = True,
    ) -> None:
        del content_type
        if not isinstance(content, bytes):
            raise StorageError("Local storage content must be bytes")
        self._check_size(len(content))

        async def chunks() -> AsyncIterator[bytes]:
            yield content

        await self._write_stream(key, chunks(), overwrite=overwrite)

    async def put_stream(
        self,
        key: str,
        stream: AsyncIterable[bytes],
        *,
        content_type: str | None = None,
        overwrite: bool = True,
    ) -> int:
        del content_type
        return await self._write_stream(key, stream, overwrite=overwrite)

    async def get(self, key: str) -> bytes:
        path = self._path(key)
        try:
            async with aiofiles.open(path, "rb") as handle:
                return cast(bytes, await handle.read())
        except FileNotFoundError as exc:
            raise StorageError(f"Storage object not found: {key}") from exc

    async def stream(self, key: str, *, chunk_size: int = 64 * 1024) -> AsyncIterator[bytes]:
        path = self._path(key)
        try:
            async with aiofiles.open(path, "rb") as handle:
                while True:
                    chunk = await handle.read(chunk_size)
                    if not chunk:
                        break
                    yield chunk
        except FileNotFoundError as exc:
            raise StorageError(f"Storage object not found: {key}") from exc

    async def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    async def delete(self, key: str) -> bool:
        path = self._path(key)
        try:
            await asyncio.to_thread(path.unlink)
        except FileNotFoundError:
            return False
        except OSError as exc:
            raise StorageError(f"Could not delete storage object: {exc}") from exc
        return True

    async def copy(self, source: str, destination: str) -> None:
        source_path = self._path(source)
        destination_path = self._path(destination)
        if not source_path.is_file():
            raise StorageError(f"Storage object not found: {source}")
        await asyncio.to_thread(destination_path.parent.mkdir, parents=True, exist_ok=True)
        try:
            await asyncio.to_thread(shutil.copy2, source_path, destination_path)
        except OSError as exc:
            raise StorageError(f"Could not copy storage object: {exc}") from exc

    async def size(self, key: str) -> int:
        try:
            return self._path(key).stat().st_size
        except FileNotFoundError as exc:
            raise StorageError(f"Storage object not found: {key}") from exc

    async def url(self, key: str, *, expires: int = 3600) -> str:
        del expires
        self._path(key)
        if not self.config.public_base_url:
            raise StorageError("Local storage URL generation requires public_base_url")
        return f"{self.config.public_base_url.rstrip('/')}/{quote(key)}"


class S3Storage(StorageDriver):
    """S3-compatible storage adapter using aioboto3.

    The path is optional and live certification requires an S3-compatible test
    service. No S3 capability is claimed by the default test suite.
    """

    def __init__(self, config: StorageDiskConfig) -> None:
        super().__init__(config)
        if not config.bucket:
            raise StorageError("S3 storage requires storage.bucket")
        self._session: Any = None

    async def start(self) -> None:
        try:
            import aioboto3
        except ImportError as exc:
            raise StorageError("Install klyro-infrastructure[s3] to use S3 storage") from exc
        self._session = aioboto3.Session()

    @asynccontextmanager
    async def _client(self) -> AsyncIterator[Any]:
        if self._session is None:
            await self.start()
        kwargs: dict[str, Any] = {}
        if self.config.region:
            kwargs["region_name"] = self.config.region
        if self.config.endpoint_url:
            kwargs["endpoint_url"] = self.config.endpoint_url
        if self.config.access_key and self.config.secret_key:
            kwargs["aws_access_key_id"] = self.config.access_key
            kwargs["aws_secret_access_key"] = self.config.secret_key
        async with self._session.client("s3", **kwargs) as client:
            yield client

    async def put(
        self,
        key: str,
        content: bytes,
        *,
        content_type: str | None = None,
        overwrite: bool = True,
    ) -> None:
        del overwrite
        if not isinstance(content, bytes):
            raise StorageError("S3 storage content must be bytes")
        self._check_size(len(content))
        extra = {"ContentType": content_type} if content_type else {}
        try:
            async with self._client() as client:
                await client.put_object(
                    Bucket=self.config.bucket,
                    Key=key,
                    Body=content,
                    **extra,
                )
        except Exception as exc:
            raise StorageError(f"S3 upload failed: {type(exc).__name__}") from exc

    async def put_stream(
        self,
        key: str,
        stream: AsyncIterable[bytes],
        *,
        content_type: str | None = None,
        overwrite: bool = True,
    ) -> int:
        fd, temporary_name = tempfile.mkstemp(prefix=".klyro-s3-")
        os.close(fd)
        temporary = Path(temporary_name)
        total = 0
        try:
            async with aiofiles.open(temporary, "wb") as handle:
                async for chunk in stream:
                    if not isinstance(chunk, bytes):
                        raise StorageError("Storage streams must yield bytes")
                    total += len(chunk)
                    self._check_size(total)
                    await handle.write(chunk)
            extra = {"ContentType": content_type} if content_type else {}
            async with self._client() as client:
                await asyncio.to_thread(
                    client.upload_file,
                    str(temporary),
                    self.config.bucket,
                    key,
                    ExtraArgs=extra,
                )
            del overwrite
            return total
        except Exception as exc:
            if isinstance(exc, StorageError):
                raise
            raise StorageError(f"S3 streaming upload failed: {type(exc).__name__}") from exc
        finally:
            await asyncio.to_thread(temporary.unlink, missing_ok=True)

    async def get(self, key: str) -> bytes:
        try:
            async with self._client() as client:
                response = await client.get_object(Bucket=self.config.bucket, Key=key)
                body = response["Body"]
                try:
                    return await asyncio.to_thread(body.read)
                finally:
                    body.close()
        except Exception as exc:
            raise StorageError(f"S3 download failed: {type(exc).__name__}") from exc

    async def stream(self, key: str, *, chunk_size: int = 64 * 1024) -> AsyncIterator[bytes]:
        try:
            async with self._client() as client:
                response = await client.get_object(Bucket=self.config.bucket, Key=key)
                body = response["Body"]
                try:
                    while True:
                        chunk = await asyncio.to_thread(body.read, chunk_size)
                        if not chunk:
                            break
                        yield chunk
                finally:
                    body.close()
        except Exception as exc:
            raise StorageError(f"S3 streaming download failed: {type(exc).__name__}") from exc

    async def exists(self, key: str) -> bool:
        try:
            async with self._client() as client:
                await client.head_object(Bucket=self.config.bucket, Key=key)
            return True
        except Exception:
            return False

    async def delete(self, key: str) -> bool:
        try:
            async with self._client() as client:
                await client.delete_object(Bucket=self.config.bucket, Key=key)
            return True
        except Exception as exc:
            raise StorageError(f"S3 delete failed: {type(exc).__name__}") from exc

    async def copy(self, source: str, destination: str) -> None:
        try:
            async with self._client() as client:
                await client.copy_object(
                    Bucket=self.config.bucket,
                    CopySource={"Bucket": self.config.bucket, "Key": source},
                    Key=destination,
                )
        except Exception as exc:
            raise StorageError(f"S3 copy failed: {type(exc).__name__}") from exc

    async def size(self, key: str) -> int:
        try:
            async with self._client() as client:
                response = await client.head_object(Bucket=self.config.bucket, Key=key)
            return int(response["ContentLength"])
        except Exception as exc:
            raise StorageError(f"S3 size lookup failed: {type(exc).__name__}") from exc

    async def url(self, key: str, *, expires: int = 3600) -> str:
        try:
            async with self._client() as client:
                return str(
                    await client.generate_presigned_url(
                        "get_object",
                        Params={"Bucket": self.config.bucket, "Key": key},
                        ExpiresIn=expires,
                    )
                )
        except Exception as exc:
            raise StorageError(f"S3 URL generation failed: {type(exc).__name__}") from exc


class StorageManager:
    """Own named storage disks for an application."""

    def __init__(self, config: StorageConfig) -> None:
        self.config = config
        self._disks: dict[str, StorageDriver] = {}
        self._started = False

    @classmethod
    def from_config(cls, config: Config) -> StorageManager:
        return cls(StorageConfig.from_config(config))

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> StorageManager:
        return cls(StorageConfig.from_mapping(values))

    def disk(self, name: str | None = None) -> StorageDriver:
        resolved = self.config.default if name is None else name
        existing = self._disks.get(resolved)
        if existing is not None:
            return existing
        try:
            settings = self.config.disks[resolved]
        except KeyError as exc:
            raise StorageError(
                f"Unknown storage disk {resolved!r}; configured: {', '.join(self.config.disks)}"
            ) from exc
        driver: StorageDriver = (
            S3Storage(settings) if settings.driver == "s3" else LocalStorage(settings)
        )
        self._disks[resolved] = driver
        return driver

    async def start(self) -> None:
        if self._started:
            return
        for name in self.config.disks:
            await self.disk(name).start()
        self._started = True

    async def close(self) -> None:
        for disk in reversed(list(self._disks.values())):
            await disk.close()
        self._disks.clear()
        self._started = False

    async def health(self) -> dict[str, bool]:
        return {name: await self.disk(name).health() for name in self.config.disks}

    def __repr__(self) -> str:
        return f"StorageManager(default={self.config.default!r}, disks={list(self.config.disks)})"
