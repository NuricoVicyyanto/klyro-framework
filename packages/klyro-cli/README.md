# klyro-cli

The Klyro command-line interface, application generator, and code generators.

```bash
klyro new hello-world
cd hello-world
klyro install
klyro serve
klyro route:list
klyro make:controller Billing
klyro make:service Billing
klyro make:middleware Audit
klyro make:provider Billing
klyro make:exception Payment
klyro make:model Note
klyro make:migration create_notes_table
klyro migrate
klyro migrate:status
klyro db:seed
klyro about
klyro --version
```

The CLI depends on `klyro-core` for the application contract, Uvicorn for the
development server, and Click for command parsing. It never becomes a dependency
of the framework kernel.

v0.3.0 adds model generation, database lifecycle commands, Alembic migration
commands, seeder execution, destructive-migration safeguards, and production
configuration awareness while preserving the existing registry and generator
conventions.

See the [repository README](../../README.md),
[architecture documentation](../../docs/framework/architecture.md), and
[CLI reference](../../docs/framework/cli.md) for full documentation.

Licensed under the MIT License.
