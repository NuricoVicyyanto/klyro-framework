from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from klyro_infrastructure import (
    LocalStorage,
    PathSecurityError,
    StorageError,
    StorageManager,
    UploadTooLargeError,
)
from klyro_infrastructure.config import StorageDiskConfig


async def _local(tmp_path: Path, *, limit: int = 1000) -> LocalStorage:
    storage = LocalStorage(
        StorageDiskConfig(
            driver="local",
            root=str(tmp_path / "root"),
            upload_limit=limit,
            public_base_url="https://cdn.example.test",
        )
    )
    await storage.start()
    return storage


async def test_local_storage_crud_stream_and_url(tmp_path: Path) -> None:
    storage = await _local(tmp_path)
    try:
        await storage.put("folder/file.txt", b"hello", content_type="text/plain")
        assert await storage.get("folder/file.txt") == b"hello"
        assert await storage.exists("folder/file.txt") is True
        assert await storage.size("folder/file.txt") == 5
        assert await storage.url("folder/file.txt") == "https://cdn.example.test/folder/file.txt"

        chunks = [chunk async for chunk in storage.stream("folder/file.txt", chunk_size=2)]
        assert b"".join(chunks) == b"hello"

        await storage.copy("folder/file.txt", "copied.txt")
        assert await storage.get("copied.txt") == b"hello"
        assert await storage.delete("folder/file.txt") is True
        assert await storage.delete("folder/file.txt") is False
    finally:
        await storage.close()


async def test_local_storage_streaming_and_upload_limits(tmp_path: Path) -> None:
    storage = await _local(tmp_path, limit=5)

    async def good_stream() -> object:
        yield b"he"
        yield b"llo"

    assert await storage.put_stream("streamed.txt", good_stream()) == 5
    assert await storage.get("streamed.txt") == b"hello"

    with pytest.raises(UploadTooLargeError):
        await storage.put("too-large.txt", b"123456")

    async def large_stream() -> object:
        yield b"123"
        yield b"456"

    with pytest.raises(UploadTooLargeError):
        await storage.put_stream("too-large-2.txt", large_stream())
    assert await storage.exists("too-large-2.txt") is False


async def test_local_storage_rejects_unsafe_paths(tmp_path: Path) -> None:
    storage = await _local(tmp_path)
    try:
        for key in ("../escape", "/absolute", "folder/../../escape", "a\\..\\escape", ""):
            with pytest.raises(PathSecurityError):
                await storage.put(key, b"x")
        with pytest.raises(StorageError, match="URL generation"):
            no_url = LocalStorage(StorageDiskConfig(root=str(tmp_path / "other")))
            await no_url.start()
            await no_url.url("safe.txt")
    finally:
        await storage.close()


async def test_storage_manager_and_concurrent_writes(tmp_path: Path) -> None:
    manager = StorageManager.from_mapping(
        {
            "default": "local",
            "disks": {
                "local": {
                    "driver": "local",
                    "root": str(tmp_path / "manager"),
                }
            },
        }
    )
    await manager.start()
    try:
        disk = manager.disk()

        async def write(index: int) -> None:
            await disk.put(f"items/{index}.txt", str(index).encode())

        await asyncio.gather(*(write(index) for index in range(10)))
        for index in range(10):
            assert await disk.get(f"items/{index}.txt") == str(index).encode()
    finally:
        await manager.close()
