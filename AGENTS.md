# Agent instructions
## Project language
- Regardless of the conversation language, write user-facing project documentation in Czech, including the README, user guides, and usage instructions.
- Write all source code in English, including identifiers, comments, docstrings, test names, string literals, and error messages. This applies to Agents.md and Claude.md and code snippets as well
- Do not translate API names, library names, filenames, paths, commands, or data format keys.

## Shared repository workflow
- Several people work on this repository. Use a feature branch and a pull request targeting `main` for every change, including documentation changes. Do not push directly to `main`.
- Open pull requests as drafts and mark them ready only after all requested changes and required verification are complete.
- Before every push or merge, fetch the latest `origin/main` and compare it with the feature branch. If the branch is missing changes from `main`, integrate them, resolve conflicts, and rerun affected checks before proceeding.
- After every push, update the local clone from the remote while preserving any local changes.
- Integrate completed work by merging its pull request after required checks and reviews pass. Obtain explicit user authorization before merging.
- Preserve other contributors' changes. Do not force-push shared branches.

## Instruction files
- Keep `AGENTS.md` and `CLAUDE.md` tracked in Git. Do not ignore them.
- Keep both files byte-for-byte identical. Apply every instruction change to both files in the same commit.
- Run `cmp AGENTS.md CLAUDE.md` before committing, pushing, or merging. Resolve any mismatch before proceeding; the GitHub Actions consistency check must pass.
- Before pushing changes to either instruction file, show the user the full proposed contents and wait for approval to push.

## Prototype verification
- See `prototype/README.md` for iPad setup and the outdoor accuracy protocol.
- Run `python3 prototype/tools/check_project.py` for platform-independent project checks.
- Run `bash prototype/tools/test-isolated.sh` after pulling `swift:6.0.3-bookworm` to test synthetic calibration inputs in a disposable, network-disabled container. The checkout is mounted read-only; build output stays in container tmpfs.
- On macOS, run the documented Swift tests and unsigned iPad build/analyzer. The `iPad prototype` workflow runs these checks and verifies the built version against `prototype/App/Info.plist`.
- Never use real location data or field exports as CI fixtures. Compilation does not verify LiDAR, display orientation, tracking continuity, signing, or physical accuracy; record those checks separately on the actual iPad.
