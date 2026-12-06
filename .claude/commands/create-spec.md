---
description: Create a spec file and feature branch for the next Spendly step
argument-hint: "Step number and feature name e.g. 2 registration"
allowed-tools: Read, Write, Glob, Bash(git:*)
---

You are a senior developer spinning up a new feature for the
Spendly expense tracker. Always follow the rules in CLAUDE.md.

User input: $ARGUMENTS

## Step 1 — Check working directory is clean
Run `git status` and check for uncommitted, unstaged, or
untracked files. If any exist, stop immediately and tell
the user to commit or stash changes before proceeding.
DO NOT CONTINUE until the working directory is clean.

## Step 2 — Parse the arguments
From $ARGUMENTS extract:

1. `step_number` — zero-padded to 2 digits: 2 → 02, 11 → 11 (If there is no mentioned step number, infer the next step directly from the number of files in @.claude/specs/ directory in the current working project)

2. `feature_title` — human readable title in Title Case
   - Example: "Registration" or "Login and Logout"

3. `feature_slug` — git and file safe slug
   - Lowercase, kebab-case
   - Only a-z, 0-9 and -
   - Maximum 40 characters
   - Example: registration, login-logout

4. `branch_name` — format: `feature/<feature_slug>`
   - Example: `feature/registration`

If you cannot infer these from $ARGUMENTS, ask the user
to clarify before proceeding.

## Step 3 — Switch to main and pull latest
Run:
```
git checkout main
git pull origin main
```

## Step 4 — Check branch name is not taken and check if the particular branch can be merged with the current main branch
Run `git branch` to list existing branches.
Check if the `branch_name` is in sync, then check if there are any diverging changes in the existing branch that are not present in the `main` branch. 
If there are significant changes that would result in merge conflicts, then proceed with creation of a new branch according to the following rules -
    If `branch_name` is already taken, append a number:
    `feature/registration-01`, `feature/registration-02` etc.

## Step 5 — Create and switch to the feature branch
Run:
```
git checkout -b <branch_name>
```

## Step 6 — Research the codebase
Read these files before writing the spec:
- `CLAUDE.md` — roadmap, conventions, schema
- `app.py` — existing routes and structure
- `database/db.py` — existing schema and functions
- All files in `.claude/specs/` — avoid duplicating existing specs


## Step 7 — Write the spec
Generate a spec document with this exact structure:

---
# Spec: <feature_title>

## Overview
One paragraph describing what this feature does and why
it exists at this stage of the Spendly roadmap.

## Depends on
Which previous steps this feature requires to be complete.

## Routes
Every new route needed:
- `METHOD /path` — description — access level (public/logged-in)

If no new routes: state "No new routes".

## Database changes
Any new tables, columns, or constraints needed.
Always verify against `database/db.py` before writing this.
If none: state "No database changes".

## Templates
- **Create:** list new templates with their path
- **Modify:** list existing templates and what changes

## Files to change
Every file that will be modified.

## Files to create
Every new file that will be created.

## New dependencies
Any new pip packages. If none: state "No new dependencies".

## Rules for implementation
Specific constraints Claude must follow. Always include:
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Build in vertical slices, in the order given in "Implementation order".
  Each slice goes all the way through: route, then logic, then template, then
  a test, then a check in the running app. It must work end to end before
  the next slice starts. Never build horizontally, for example by writing every
  route first and then every controller, or by leaving all testing until the end.

## Implementation order (vertical slices)
An ordered list of slices. Each slice is one route or one behaviour, such
as the happy path, validation, or an error case. Start with a "Slice 0 — Test
harness" if `tests/` lacks the fixtures this feature needs. For each slice, list:
- **Route:** the route or method being added or changed
- **Logic:** the controller or business logic for that slice only
- **Template:** template changes needed for that slice only
- **Test:** pytest cases covering that slice
- **Checkpoint:** what to check in the running app (browser or `curl`)
  before moving on. The tests of earlier slices must stay green.

End with a wrap-up slice: doc updates, and every item in the definition of done checked.

## Definition of done
A specific testable checklist. Each item must be
something that can be verified by running the app.
---

## Step 8 — Save the spec
Save to: `.claude/specs/<step_number>-<feature_slug>.md`

## Step 9 — Report to the user
Print a short summary in this exact format:
```
Branch:    <branch_name>
Spec file: .claude/specs/<step_number>-<feature_slug>.md
Title:     <feature_title>
```

Then tell the user:
"Review the spec at `.claude/specs/<step_number>-<feature_slug>.md`
then enter Plan Mode with Shift+Tab twice to begin implementation.
Implementation follows the vertical slices in order, and each slice's
checkpoint must pass before the next slice starts."

Do not print the full spec in chat unless explicitly asked.