# klyro-view

Jinja2-powered server-side rendering, HTML/file/streaming responses, forms,
flash messages, static assets, and error pages for Klyro.

```python
from klyro_view import View

return View.render("pages/home.html", {"title": "Welcome"})
```

The package keeps Jinja2 out of `klyro-core`, escapes HTML by default, and offers
optional Vite manifest integration without implementing a bundler.
