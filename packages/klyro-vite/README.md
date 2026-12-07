# klyro-vite

Optional Vite integration for Klyro: development server URLs, HMR client,
manifest parsing, production asset resolution, CSS/JS entries, and HTML tags.

```python
from klyro_vite import Vite

vite = Vite.from_project(".")
return {"scripts": vite.script_tags("resources/js/app.js")}
```

Node.js is not required at runtime for prebuilt production assets.
