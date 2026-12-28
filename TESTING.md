# Quality Code testing profile

## Test objectives

Verify projects receive the selected public instructions while preserving existing custom context and verification commands. Test explicit migration from legacy Swarms selections, installer refresh, malformed markers, idempotence and ZIP composition.

Prove the CLI can bootstrap a usable project, preserve existing content during adoption, refuse wrapper collisions, route actual configured paths, produce scoped audit packets, and surface verification failures. Confirm installation in an isolated home directory and restrict skill distribution to intended files.

## Product risks

| Risk | Level | Evidence |
| --- | --- | --- |
| Bootstrap or upgrade overwrites content | High | Temporary-project preservation and runtime/schema/license collision tests |
| Risk route hides a higher-risk area | High | Mixed-path fallback and parent-Git scope regression tests |
| Failed verification looks successful | High | Failing executable, unknown-profile and verdict-check tests |
| An audit covers something other than the shipped commit | High | Exact-commit scope, excluded-file and packet-match tests |
| Edited or outdated policy goes unnoticed | Normal | `validate` warning tests |
| Installer ships private local state | High | Allowlist distribution and retained license tests |
| CI cannot run the advertised checks | Critical | Local equivalent; hosted matrix after publication |

## Test levels

Stdlib `unittest` integration tests drive the CLI in temporary directories, in-process for speed. The project wrapper, the project-local engine copy and the installer still run as real processes. Pure merge/routing tests assert public invariants. Repository checks assert generated engine/schema parity and local documentation links.

## Test data and environment

Offline by default. Python 3.11+ and Git required. Fixtures contain synthetic project text and a frozen, reviewed v2 bootstrap distribution from commit `1b421119e98bf7e13e0e94d3f976236f0046c37c`; installer uses an isolated home. No credentials, customer data, live providers, or production environments. Unit tests must not mutate the repository.

## Non-functional coverage

Preservation and fail-visible verification are covered. CI is configured for Python 3.11 to 3.15 on Ubuntu for pushes to `main` and pull requests (documentation-only changes skip it), and for 3.11 and 3.14 on macOS once a week or when started by hand. GitHub disables the weekly run after 60 days without repository activity; someone then has to enable it again. Only the local platform is validated before publication. Performance, Windows wrappers, adversarial filesystem/symlink behavior, and concurrent writers are not characterized.

## Manual and release evidence

Review banner rendering, README readability, initial source inventory, secret filename/value-pattern scan, and large-file inventory before the first commit. A passing configured workflow is not implied until hosted Actions runs.

Reader edition: check `docs/index.html` at desktop and 375px mobile widths. Confirm embedded fonts, visible keyboard focus, local section links and no horizontal overflow. Preserve technical caveats; there is no JavaScript or external font request. Markdown remains a source-readable alternative because GitHub strips custom CSS.

## Known gaps and residual risk

The installer is not transactional. It refreshes managed skill copies and writes home settings before a potential launcher collision. Path routing and agent instructions require project-specific judgment. The tool does not enforce merge protection. `check-audit` validates a verdict's format, scope and recorded profile runs, but cannot prove that the auditor ran them. Documentation does not claim certification or measured outcome improvement.

## Verification profiles

`fast` checks distribution parity, the audit gate, the installer and the download packs in seconds. `changed` runs the whole test suite. `full` and `release` add parity and whitespace checks. The benchmark suites run in [quality-code-benchmarks](https://github.com/AethDesign/quality-code-benchmarks), which also keeps the dated pilot notes that used to be here.

## Independent audit gate

Scripts, templates, schemas, and agent policy require a fresh read-only audit after full verification. CI changes also require release verification. See `SKILL.md` and `references/AUDIT_PROTOCOL.md`.

## Maintenance rules

Behavioral fixes need focused regression tests. Do not retry flaky checks until green. Keep `.quality/quality.py` synchronized with `scripts/quality_code.py` and the project-local schema synchronized with its template.

## Modular standards and visual gate delivery

Module tests cover init/adopt/upgrade selection, configuration preservation, malformed input and visual packet declarations without code-risk inflation. Installer tests verify selected global defaults, no optional-policy leakage, preserved custom guidance and invalid selection refusal. Deterministic instruction ZIP tests check manifests, one foundation, selected-only content, collision safety and reproducibility. Repository checks reject canonical-template and published-archive drift. Inspect the public module/download presentation at desktop and mobile sizes. The policy requires fresh independent visual review for new/substantial frontend scope, blockers fixed and re-reviewed; delivery tests do not prove agent compliance or certify legal/accessibility completeness.

## Secret-access boundary delivery

Composition, installer and deterministic-pack tests verify delivery in every module selection without duplicating the shared foundation. Independent scenario review must cover environment examples, credential/key files, case variants and secret-labelled folders, `scr` versus ordinary `src`, symlink/recursive/tool/helper bypasses, generic task instructions versus scoped existing permission, a project-defined local command loading `.env` versus opening, printing or editing it, avoiding secret output even when access is authorized, and safe remaining work when protected evidence is unavailable. This is instruction delivery and review, not proof of model compliance or an OS sandbox. Do not use real secrets as fixtures.

## Editorial verification

Stage only the files intended for the change, then run `./quality verify docs`. It accepts a fixed list of existing Markdown files and `docs/index.html` when their executable markup, styles, attributes and templates are unchanged. It checks changed documents and local link targets using Git metadata, without opening target files. To check commits, run `python3 -B scripts/verify_docs.py --base <base> --head <head>`. Use focused visual checks for visible copy changes. The gate covers the staged or committed diff only.

CI runs that check with a sparse checkout of the checker alone. Unknown bases, mixed diffs, policy files and page behavior changes retain full verification. Only a passing docs check on the complete staged copy scope qualifies for the editorial exception in `AGENTS.md`. The CI workflow hard-routes changes to its workflow and checker to full verification before invoking the candidate checker.
