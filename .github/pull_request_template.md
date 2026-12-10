## What does this change?

<!-- One or two sentences. Link the issue it fixes, for example "Fixes #12". -->

## Why?

<!-- The problem this solves for people running the dashboard. -->

## How was it tested?

<!-- Tests added or changed, and any manual check (for example on Windows). -->

## Checklist

- [ ] `uv run python -m unittest discover -v -s tests` passes
- [ ] New behaviour has a test that fails without the change
- [ ] `README.md` is updated if behaviour or setup changed
- [ ] UI changes include a screenshot with sample data only
- [ ] No real task names, server names, paths, passwords or log contents are included
- [ ] The change keeps the dashboard local-only by default and accepts no scripts or commands from the browser
