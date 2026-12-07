# Static Assets

`klyro-view` serves local static files and resolves asset URLs through a manifest.
It does not implement a JavaScript bundler.

## Configuration

```python
# config/assets.py
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

CONFIG = {
    "base_path": str(BASE_DIR),
    "url_prefix": "/static",
    "public_dir": "public",
    "assets_dir": "resources/assets",
    "build_dir": "public/static",
    "manifest": "public/static/manifest.json",
    "cache_max_age": 3600,
    "vite_dev_server": None,
    "vite_manifest": None,
}
```

Template usage:

```html
<link rel="stylesheet" href="{{ asset('css/app.css') }}">
<script src="{{ asset('js/app.js') }}" defer></script>
```

`asset()` returns a manifest-mapped URL when available, otherwise the source URL
under `url_prefix`.

## Development

`resources/assets` is served directly through `StaticFilesMiddleware`. Files are
resolved only inside configured public, source, and build roots. Absolute paths,
`..` segments, NUL bytes, and unknown files are rejected.

Static responses include:

- MIME type detection
- `Cache-Control: public, max-age=...`
- ETag validation with `304 Not Modified`
- `GET`/`HEAD` only

## Production fingerprinting

```bash
klyro assets:build
klyro assets:manifest
```

`assets:build` copies each source asset into `public/static` with a content-hash
name, writes `manifest.json`, and makes `asset()` return the hashed URL. This is
fingerprinting, not bundling.

`assets:manifest` writes the manifest when missing and prints its contents.

## Vite integration

Vite remains optional. Point `vite_manifest` at a Vite manifest:

```json
{
  "resources/js/app.js": {
    "file": "assets/app-123.js",
    "css": ["assets/app-123.css"]
  }
}
```

`vite_dev_server` switches URL generation to the dev server. Klyro does not run
Vite automatically. Run Vite through the application's own Node toolchain, then
set the manifest or dev-server URL.

## Security

- Do not serve the project root or arbitrary user-selected paths.
- Keep uploaded files outside `public/` unless the application explicitly intends
  them to be public.
- Use a CDN or reverse proxy for large production assets if appropriate.
- Fingerprinted assets can use long cache lifetimes; HTML should remain uncached
  or revalidated.

## Limitations

- No built-in SASS/LESS/TypeScript compiler.
- No custom bundler or dependency graph.
- Vite integration is manifest/URL only.
