# Agent instructions

## Project language

- Regardless of the conversation language, write user-facing project documentation in Czech, including the README, user guides, and usage instructions.
- Write agent instructions and developer-only documentation in English.
- Write all source code in English, including identifiers, comments, docstrings, test names, string literals, and error messages.
- Keep code examples and commands in English. Write their surrounding explanations in the language of the document.
- Do not translate API names, library names, filenames, paths, commands, or data format keys.

## Shared repository workflow

- Several people work on this repository. Use a feature branch and a pull request targeting `main` for every change, including documentation changes. Do not push directly to `main`.
- Open pull requests as drafts and mark them ready only after all requested changes and required verification are complete.
- Before every push or merge, fetch the latest `origin/main` and compare it with the feature branch. If the branch is missing changes from `main`, integrate them, resolve conflicts, and rerun affected checks before proceeding.
- Integrate completed work by merging its pull request after required checks and reviews pass. Obtain explicit user authorization before merging.
- Preserve other contributors' changes. Do not force-push shared branches.

## Instruction files

- Keep `AGENTS.md` and `CLAUDE.md` tracked in Git. Do not ignore them.
- Keep both files byte-for-byte identical. Apply every instruction change to both files in the same commit.
- Run `cmp AGENTS.md CLAUDE.md` before committing, pushing, or merging. Resolve any mismatch before proceeding; the GitHub Actions consistency check must pass.
- Before pushing changes to either instruction file, show the user the full proposed contents and wait for approval to push.
