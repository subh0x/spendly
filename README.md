# Spendly

A personal expense tracker built with **Flask** and **SQLite** (amounts in ₹). Sign up, add, edit and delete expenses, and see your spending by category over any date range.

**Live demo:** https://spendly-production-632ce981.up.railway.app (demo login: `demo@spendly.com` / `demo123`)

> I built this project while taking **[Agentic Coding using Claude Code](https://learnwith.campusx.in/courses/Agentic-Coding-using-Claude-Code-Notes-6a08ab8cdbfd8e015ca89617#tableofcontents)** by **CampusX** (the [YouTube playlist](https://www.youtube.com/playlist?list=PLKnIA16_RmvaYH3poI0oJvbDF4zEvpq8W) plus its notes). The course uses an expense-tracking app as its running example. Every feature here was built with Claude Code, step by step, using the workflow the course teaches: write a spec, plan, implement, then test and review with subagents.

## Features

- **Accounts:** register, sign in and sign out. Passwords are hashed with Werkzeug, and sessions use a signed cookie set to `SameSite=Lax`.
- **Profile dashboard:** total spent, number of transactions, top category, recent transactions and a category breakdown.
- **Date filtering:** custom `from` / `to` ranges plus "This month", "Last 30 days" and "All time" shortcuts.
- **Expense CRUD:** add, edit and delete expenses with server-side validation. Ownership is enforced in SQL, so you can never see or change another user's expense.
- **Double-submit guard:** a double-click on any form submits it only once.

## Tech stack

| Layer | Tools |
|---|---|
| Backend | Python, Flask 3, Werkzeug |
| Database | SQLite (plain `sqlite3`, no ORM) |
| Frontend | Jinja2 templates, vanilla CSS and JS |
| Tests | pytest, pytest-flask |
| Production | gunicorn on [Railway](https://railway.com) with a persistent volume |

## Getting started

```bash
git clone https://github.com/subh0x/spendly.git
cd spendly
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"   # paste the output into .env as SECRET_KEY
python app.py                                              # http://localhost:5001
```

The database (`expense_tracker.db`) is created and seeded with the demo user the first time the app starts.

### Running tests

```bash
pytest                                  # whole suite (uses a temporary DB)
pytest tests/test_auth.py::test_name    # a single test
```

### Configuration

| Variable | Required | Purpose |
|---|---|---|
| `SECRET_KEY` | yes | Signs the session cookie. The app won't start without it. |
| `DATABASE_PATH` | no | Where the SQLite file lives. Defaults to `expense_tracker.db` in the project root. |

## Deployment

Production runs on Railway as the `spendly` service:

- Start command: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4`. It uses one worker because the app creates and seeds the database when it starts.
- A volume is mounted at `/data`, with `DATABASE_PATH=/data/expense_tracker.db`, so data survives redeploys.
- `SECRET_KEY` is set as a Railway variable.

To deploy, run `railway up` from the project folder.

## Project structure

```
app.py                 # all routes, validation, template filters
database/
  db.py                # get_db(), init_db(), seed_db(), CATEGORIES
  queries.py           # per-user query helpers (no Flask imports)
templates/             # Jinja templates, all extending base.html
static/css/style.css   # one stylesheet built on CSS design tokens
static/js/main.js      # global script (double-submit guard)
tests/                 # pytest suite with a temporary DB per test
CLAUDE.md              # project context for Claude Code
.claude/               # specs, slash commands, subagents and skills used to build the app
```

## How Claude Code was used to build it

Each feature went through the same loop, and the files that drove it are committed in `.claude/`:

1. **`/create-spec`** writes a spec for the next step (`.claude/specs/01-database-setup.md` … `09-delete-expense.md`) and creates a feature branch.
2. **Plan mode** turns the spec into an implementation plan (kept locally in `.claude/plans/`, which is gitignored), and Claude implements it. **`CLAUDE.md`** gives Claude the project context.
3. **`/test-feature <spec>`** runs two custom subagents: `spendly-test-writer` writes pytest cases from the spec rather than from the code, and `spendly-test-runner` runs and analyses them.
4. **`/code-review-feature <spec>`** runs `spendly-security-reviewer` and `spendly-quality-reviewer` in parallel on the diff.
5. The feature is merged through a pull request.

Other pieces used along the way: the **`spendly-ui-designer`** skill for consistent UI, the **`/seed-user`** and **`/seed-expense`** commands for realistic test data, and the **Railway plugin** (a skill plus an MCP server) for deployment.

## Key learnings from the course

These are my takeaways from the 15 videos in the [playlist](https://www.youtube.com/playlist?list=PLKnIA16_RmvaYH3poI0oJvbDF4zEvpq8W), each tied to how it shows up in this repo.

1. **Learn AI coding the right way (no vibe coding):** Claude Code is an agent that reads the codebase, plans, edits and runs commands, but you stay the engineer. Break work into small, reviewable steps and read every diff instead of accepting code blindly. This app was built in nine numbered steps for that reason.
2. **Setting up Claude Code:** install the CLI, sign in, and run `claude` from the project root so it has the whole repo as its working context.
3. **Slash commands:** built-in commands control the session itself, for example `/init` to create a `CLAUDE.md`, `/clear` and `/compact` to manage context, `/model` to switch models and `/help` to list commands.
4. **Making code changes and using images as context:** give precise, scoped instructions, and point at files and lines instead of describing them vaguely. Pasting a screenshot works as context too, which is how the duplicate-expense bug was reported and then traced through the server logs.
5. **Context window management:** the context window is finite, and quality drops as it fills up. Clear it between unrelated tasks, compact long sessions, and keep big file dumps out of the main conversation. Subagents (point 11) help with this too.
6. **CLAUDE.md, the most important file:** it's persistent project memory that Claude loads every session: commands, architecture, conventions and gotchas. Keep it accurate as the code changes. This repo's `CLAUDE.md` documents every route, helper and design rule, and is updated with each feature.
7. **Spec-driven development:** write what to build first (requirements, routes, edge cases, acceptance criteria), then let Claude build to the spec. Specs make output predictable and give tests something to check against. See `.claude/specs/`.
8. **Plan mode and Ultraplan:** in plan mode Claude explores and proposes a plan without editing anything (Shift+Tab cycles modes). Review and adjust the plan before any code is written. Ultraplan does deeper planning for larger changes.
9. **Custom slash commands:** turn a prompt you keep repeating into a Markdown file under `.claude/commands/`, with arguments (`$ARGUMENTS`) and frontmatter. This repo has `/create-spec`, `/test-feature`, `/code-review-feature`, `/seed-user` and `/seed-expense`.
10. **Skills:** a skill is a folder with a `SKILL.md` (instructions plus optional scripts and resources) that Claude loads automatically when a task matches its description, so it costs no context until it's needed. Example: `.claude/skills/spendly-ui-designer`.
11. **Subagents and their context and cost benefits:** a subagent runs in its own fresh context window and returns only a summary. That keeps the main conversation lean, lets work run in parallel, and saves tokens on noisy tasks like searching or running tests.
12. **Custom subagents:** define your own workers in `.claude/agents/` with a focused system prompt, limited tools and a chosen model. This repo has four: a test writer, a test runner, and security and quality reviewers (read-only tools, Sonnet model). The reviewers run in parallel.
13. **MCP (Model Context Protocol):** an open standard for connecting Claude to external tools and data (GitHub, databases, cloud platforms) through MCP servers, so Claude can act on real systems and not just local files.
14. **Hooks:** shell commands configured in `settings.json` that run automatically on lifecycle events (`PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `Stop` and others). Use them for guarantees that shouldn't depend on the model remembering, like formatting after every edit, blocking dangerous commands or sending notifications.
15. **Plugins:** bundle commands, skills, subagents, hooks and MCP servers into one installable package, shared through marketplaces (`/plugin marketplace add …`, then `/plugin install …`). This app was deployed with the official Railway plugin.

## Acknowledgements

- [CampusX](https://learnwith.campusx.in) for the *Agentic Coding using Claude Code* course and notes.
- Built with [Claude Code](https://claude.com/claude-code) by Anthropic.
