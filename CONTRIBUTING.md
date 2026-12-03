# Contributing

Start with the [technical context](CONTEXTO_PROJETO.md) and [roadmap](ROADMAP.md). Open a focused pull request against `main` and document the commands run, test results, and any unresolved assumptions. Submit original contributions under the [MIT License](LICENSE). Follow [LICENSING.md](LICENSING.md) for source, notices, and redistribution terms when contributing third-party material.

## Local checks

From the repository root, use Git and Python 3.11 or newer. On Windows, you can run these commands from the repository in WSL.

```bash
python3 scripts/check_repository.py
python3 -B -m unittest discover -s tests -v
```

The repository check examines tracked paths and Git-visible untracked files, rejects tracked paths covered by repository ignore rules, and verifies release metadata, project UTF-8 text, kernel source, internal symlinks and hash-pinned upstream exceptions. The tests use temporary synthetic files and require no phone, images, or third-party Python packages.

## Commit and pull request messages

Follow [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/). Use `type(scope): summary` with an optional lowercase scope. A scope starts with a letter or digit and may include digits, periods, slashes, underscores, or hyphens. Supported types are `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`, `refactor`, `revert`, `style`, and `test`. Use `!` or a `BREAKING CHANGE:` footer to mark breaking changes. Put `!` in the pull request title for a breaking change that will be conveyed in the squash commit header.

Use a conventional title such as `docs(repo): establish the project foundation` for each pull request. CI checks the title. When squash-merging, maintainers use the validated title as the commit header. Authors can check a proposed commit header locally:

```bash
python3 scripts/check_repository.py --commit-header 'docs(repo): clarify reporting policy'
```

## Versioning and release review

[Semantic Versioning 2.0.0](https://semver.org/) applies to the project's public interfaces and documented behavior. During initial development (`0.y.z`), interfaces can change. Use patch increments for compatible corrections and minor increments for new capabilities or breaking changes in the `0.y.z` series. Document breaking changes in the changelog. After `1.0.0`, breaking changes require a major increment.

Record the planned or published `MAJOR.MINOR.PATCH` value in [VERSION](VERSION). Development snapshots may use a SemVer suffix such as 0.3.0-r3c. Before an approved publication, move its changes from `Unreleased` to a dated `## [MAJOR.MINOR.PATCH] - YYYY-MM-DD` heading. For a separately approved tagged release, after CI succeeds on `main`, create an annotated `vMAJOR.MINOR.PATCH` tag for that commit. The tag must match `VERSION` and the dated entry. Verify the tag workflow after pushing the tag.

## Public content review

Keep backups, raw diagnostics, identifiers, credentials, firmware, and proprietary components outside the checkout. Review the exact staged paths and contents, including new files, and inspect the commits intended for publication. Check examples, diffs, and referenced artifacts for private data. Use explicit paths when staging. Ignore rules and CI supplement this review. See [Security](SECURITY.md) for handling sensitive reports.
