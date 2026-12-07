# Vite Integration

`klyro-vite` is an optional package. It does not bundle JavaScript itself and is
not required at runtime for an application serving prebuilt assets.

```bash
pip install klyro-vite
```

## Configuration

```python
# config/vite.py
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

CONFIG = {
    "base_path": str(BASE_DIR),
    "mode": "production",  # development | production
    "dev_server": "http://localhost:5173",
    "manifest": "public/build/.vite/manifest.json",
    "build_dir": "public/build",
    "base_url": "/build",
    "react_refresh": False,
}
```

The package resolves entries from the Vite manifest:

```json
{
  "resources/js/app.js": {
    "file": "assets/app-a1b2c3.js",
    "css": ["assets/app-a1b2c3.css"],
    "imports": ["_vendor.js"]
  },
  "_vendor.js": {
    "file": "assets/vendor-9f8e7d.js"
  }
}
```

## Development and HMR

Run Vite alongside Klyro:

```bash
klyro assets:dev
```

Set `mode="development"` and point `dev_server` at the running Vite server. The
helper returns the `/@vite/client` HMR client and the source entry URL:

```python
from klyro_vite import Vite

vite = Vite.from_project(".", mode="development")
html = vite.tags("resources/js/app.js")
```

For React projects, set `react_refresh=True` to include the Vite React refresh
preamble.

## Production

```bash
klyro assets:build --vite
```

Or run the Vite build through the frontend project's own Node toolchain, then
point `manifest` at the generated `.vite/manifest.json`.

```python
vite = Vite.from_project(".", mode="production")
return {"scripts": vite.script_tags("resources/js/app.js")}
```

Production tags include the generated module script, modulepreload hints, and
CSS links. Fingerprinted file names are resolved from the manifest.

## Using tags in templates

`Vite.tags()` returns a Markup value containing only generated, trusted tags:

```html
{{ vite.tags("resources/js/app.js") }}
```

Do not pass user input to `Vite` entry names. Entry names must match manifest keys.

## CLI

```bash
klyro assets:dev
klyro assets:build --vite
```

These commands require `package.json` and `npm` on `PATH`. The default
`klyro assets:build` without `--vite` performs Klyro's local fingerprinting
instead of invoking Vite.

## Failure handling

Common errors are explicit:

- missing manifest → run the Vite build or fix `manifest`
- missing entry → check the manifest key
- invalid dev server/base URL → fix configuration
- missing `package.json`/`npm` → install Node tooling or use prebuilt assets

## Limitations

- No JavaScript bundler is implemented by Klyro.
- No Vite plugin or process manager is included.
- Node.js is a development/build dependency only; deployed applications can
  serve prebuilt files without it.
