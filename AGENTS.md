# Agent instructions
## Project language
- Regardless of the conversation language, write user-facing project documentation in Czech, including the README, user guides, and usage instructions.
- Write all source code in English, including identifiers, comments, docstrings, test names, string literals, and error messages. This applies to Agents.md and Claude.md and code snippets as well
- Do not translate API names, library names, filenames, paths, commands, or data format keys.

## Shared repository workflow
- Several people and agents work on this repository. Never push directly to `main`. Every change, including documentation, reaches `main` only through a merged pull request.
- A draft pull request is the unit of work. Start every task by setting one up, even when the user only asks for a change and says nothing about branches or pull requests:
  1. Run `gh pr list --state open` and check whether an open pull request already covers the task. If one does, check out its branch and continue there instead of creating a new branch.
  2. Otherwise create a feature branch from the latest `origin/main`, make the first commit (use `git commit --allow-empty -m "<subject>"` if there is nothing to commit yet), push the branch, and immediately open a draft pull request targeting `main` with `gh pr create --draft`.
- Pushing the branch and opening its draft pull request are part of every task and need no separate user approval. Never leave a pushed branch without a pull request, and never leave work only in local commits at the end of a session.
- Keep one branch and one draft pull request per task. Push follow-up commits, review fixes, and requested changes to that same pull request instead of creating new branches. Create another branch only for clearly separate work, and open its own draft pull request right away.
- Keep the pull request description current: what the change does, what is still open, and which checks were run.
- Mark the pull request ready for review only after all requested changes and required verification are complete.
- If a task is abandoned, close its pull request with a short comment explaining why instead of leaving the branch behind.
- Before every push or merge, fetch the latest `origin/main` and compare it with the feature branch. If the branch is missing changes from `main`, integrate them, resolve conflicts, and rerun affected checks before proceeding.
- After every push, update the local clone from the remote while preserving any local changes.
- Integrate completed work by merging its pull request after required checks and reviews pass. Obtain explicit user authorization before merging.
- Preserve other contributors' changes. Do not force-push shared branches.

## Instruction files
- Keep `AGENTS.md` and `CLAUDE.md` tracked in Git. Do not ignore them.
- Keep both files byte-for-byte identical. Apply every instruction change to both files in the same commit.
- Run `cmp AGENTS.md CLAUDE.md` before committing, pushing, or merging. Resolve any mismatch before proceeding; the GitHub Actions consistency check must pass.
- Before pushing changes to either instruction file, show the user the full proposed contents and wait for approval to push.

## Target device
- The app targets one physical device: an iPad Pro, Cellular model, with a built-in GNSS (GPS) receiver and a LiDAR scanner. The app requires iPadOS 18.0 or newer.
- Available hardware: rear cameras for ARKit world tracking (visual-inertial odometry), LiDAR scene depth and mesh reconstruction, GNSS through CoreLocation, magnetometer, accelerometer, gyroscope, and cellular data. There is no RTK receiver or other external positioning hardware.
- Plan for consumer GNSS accuracy of several metres and a compass heading error of roughly 10 to 20 degrees. Do not rely on GPS or the compass alone for sub-metre or sub-degree accuracy; use the calibration approaches documented in `docs/research/notes/`.
- Features may use LiDAR raycasts, scene depth, and scene reconstruction. Check support at runtime (for example `ARWorldTrackingConfiguration.supportsSceneReconstruction(_:)` and `supportsFrameSemantics(.sceneDepth)`) so the app still runs in the iOS Simulator.
- The iOS Simulator and CI have no camera, LiDAR, GNSS, or motion sensors. CI only proves that the app builds and the unit tests pass. Behavior that depends on sensors must be checked on the physical iPad, so state explicitly when a change has not been tested on the device.

## Design
- Route all UI and visual design work through the frontend design skill (`fr-design`), even when the user does not mention it or the skill. This covers new screens, layout and styling changes, the 3D viewer, generated HTML pages, and charts.
- Load the skill before writing the first line of UI code or styling.
- If the skill is not available in your environment, say so in your reply and in the pull request description instead of silently skipping it.

## AI use declaration
- Do not edit `AI_USE.md` unless the user explicitly asks for a change to the AI use declaration. Do not add entries about your own work on your own initiative.

## Build and test
- Use Python 3.12 or newer in an isolated environment, for example an ignored `.venv`, installed from `requirements-dev.txt`. Keep dependency versions pinned.
- Before committing code changes, run `ruff check .`, `ruff format --check .`, and `python -m pytest` from the repository root. GitHub Actions runs the same checks.
- Tests write only to pytest temporary directories and must never modify the provided data in `assignments/`.
- Generate synthetic datasets into the ignored `synthetic/output/` directory or a temporary directory. Do not commit generated datasets, models, or other large generated files.
