# Storage

`klyro-infrastructure` provides local and S3-compatible storage.

```python
from klyro_infrastructure import StorageConfig, StorageManager

manager = StorageManager.from_mapping(
    {
        "default": "local",
        "disks": {"local": {"driver": "local", "root": "storage/app"}},
    }
)
await manager.start()
disk = manager.disk()
await disk.put("avatars/1.png", data)
assert await disk.exists("avatars/1.png")
await manager.close()
```

## Safety

- Keys must be relative.
- Empty, `.`, and `..` segments are rejected.
- The resolved path must remain under the configured root.
- Byte and stream uploads enforce `upload_limit`.
- Writes use temporary files and atomic replacement where supported.

## S3

```python
{
    "driver": "s3",
    "bucket": "my-bucket",
    "region": "us-east-1",
    "endpoint_url": None,
}
```

Install `klyro-infrastructure[s3]`. Bucket access control remains the
responsibility of the bucket policy. S3 is contract-tested but not live-certified
without `KLYRO_TEST_S3_BUCKET`.

See [Infrastructure](../infrastructure/index.md).
