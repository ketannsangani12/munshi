# Munshi — Frontend

React + TypeScript + Vite single-page app. See the [repository root README](../README.md) for
full setup instructions, environment variables, and the overall architecture.

## Quick start

```bash
npm install
cp .env.example .env   # adjust VITE_API_BASE_URL if the backend runs elsewhere
npm run dev
```

## Scripts

| Command                | Purpose                                  |
| ---------------------- | ---------------------------------------- |
| `npm run dev`          | Start the Vite dev server                |
| `npm run build`        | Type-check (`tsc -b`) and build for prod |
| `npm run preview`      | Preview the production build locally     |
| `npm run lint`         | Run ESLint                               |
| `npm run format`       | Format the codebase with Prettier        |
| `npm run format:check` | Check formatting without writing files   |

See [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) for how the `src/` folders fit together and
how to add a new module's UI.
