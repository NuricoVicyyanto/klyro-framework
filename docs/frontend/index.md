# Frontend

Klyro supports server-rendered HTML and decoupled SPA consumers without making a
JavaScript framework mandatory.

## Server-rendered

- Jinja2 layouts, pages, components, and error templates.
- Static assets with safe serving, fingerprints, and manifests.
- Pydantic forms, old input, flash messages, and CSRF.
- HTMX partial rendering/headers.
- Optional Alpine.js helpers.

## Optional Vite

`klyro-vite` resolves development-server URLs, HMR, React refresh preambles,
production manifests, and modulepreload hints. Node.js is a build/development
dependency; prebuilt assets do not require Node at runtime.

```bash
klyro assets:build
klyro assets:build --vite
klyro assets:dev
klyro assets:manifest
```

## SPA

React/Vue applications can consume the JSON API with CORS, token or session auth,
and the documented deployment topology. Klyro does not provide a SPA framework or
custom bundler.

## Guides

- [Views](views.md)
- [Static assets](assets.md)
- [Vite](vite.md)
- [HTMX and Alpine](htmx-alpine.md)
- [Forms and flash](forms.md)
- [SPA integration](spa.md)
