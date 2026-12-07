# React and Vue Integration

Klyro does not ship a SPA framework or make React/Vue dependencies. A decoupled
frontend consumes the JSON API using the same authentication, CORS, resource, and
pagination conventions described in [api.md](../api/index.md).

## Recommended layout

```text
project/
├── backend/            Klyro application
│   ├── app/
│   ├── bootstrap/
│   └── config/
└── frontend/           React or Vue application
    ├── src/
    ├── package.json
    └── vite.config.ts
```

Build the frontend separately and serve the generated static files from a CDN,
reverse proxy, or the Klyro public directory.

## Same-origin deployment

If the SPA and API share an origin, no CORS configuration is required:

```nginx
location /api/ {
    proxy_pass http://127.0.0.1:8000;
}

location / {
    root /srv/frontend/dist;
    try_files $uri /index.html;
}
```

## Separate-origin deployment

Configure explicit origins and credentials deliberately:

```python
"cors": {
    "allowed_origins": ("https://app.example.com",),
    "allow_credentials": True,
}
```

Never combine wildcard origins with credentials.

## React example

```tsx
type User = { id: number; email: string; name: string };

export async function loadUsers(cursor?: string): Promise<User[]> {
  const params = new URLSearchParams({ per_page: "20" });
  if (cursor) params.set("cursor", cursor);

  const response = await fetch(`/api/v1/users?${params}`, {
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${localStorage.getItem("token") ?? ""}`,
    },
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail ?? "Request failed");
  }

  const payload = await response.json();
  return payload.data as User[];
}
```

## Vue example

```vue
<script setup lang="ts">
import { ref, onMounted } from "vue";

const users = ref([]);
const error = ref<string | null>(null);

onMounted(async () => {
  const response = await fetch("/api/v1/users?per_page=20", {
    headers: { Accept: "application/json" },
    credentials: "include",
  });
  if (!response.ok) {
    error.value = (await response.json()).detail ?? "Request failed";
    return;
  }
  users.value = (await response.json()).data;
});
</script>

<template>
  <p v-if="error">{{ error }}</p>
  <ul v-else>
    <li v-for="user in users" :key="user.id">{{ user.email }}</li>
  </ul>
</template>
```

## Authentication choices

- **Bearer tokens**: store access tokens carefully; do not expose long-lived
  secrets in client-side source. Prefer short-lived tokens and a secure refresh
  strategy.
- **Session cookies**: use `credentials: "include"`, explicit CORS origins, and
  CSRF protection for state-changing browser requests.
- **Same-origin**: cookies plus CSRF are usually simplest for browser SPAs.

## Pagination and errors

Use `meta` and `links` from API responses:

```json
{
  "data": [],
  "meta": {"per_page": 20, "has_next": true, "next_cursor": "..."},
  "links": {"next": "/api/v1/users?cursor=..."}
}
```

Error responses use `{"detail": ...}`. Validation errors may use a structured
422 detail. Keep API error rendering JSON-only; Klyro's HTML error pages are used
only when the request explicitly accepts `text/html`.

## Vite

The frontend's own Vite setup is independent of `klyro-vite`. `klyro-vite` is
only needed when Klyro server-rendered templates use Vite-built entries. A separate
SPA can use Vite normally.

## Limitations

- No SPA router, state manager, or component framework.
- No OAuth2/OIDC provider.
- No automatic frontend/backend code generation.
- No JavaScript bundler inside Klyro.
