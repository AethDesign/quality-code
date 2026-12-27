# Testing standard for audits

This audit-only standard defines the evidence needed to accept a change. A project's `TESTING.md` adds context and may strengthen it. It may not weaken it without an explicit, recorded exception. Choose the test techniques yourself; this file holds only the rules that decide a verdict.

## Builder validation and the independent gate

Builder validation is mandatory for every change and stays proportionate: the narrowest relevant check, diagnosis, correction and rerun until stable. For a reported defect, the builder uses the original or smallest failing case to understand it, then once more to confirm the fix. This limit does not reduce an auditor's duty to be complete.

An independent audit supplements builder testing. Builder self-review cannot satisfy the gate or issue its `PASS`.

| Entry | When an independent audit is required |
| --- | --- |
| Low | Never by default |
| Normal | Only when the user asks, or unresolved evidence raises the actual risk to high |
| High and critical | Always, after the builder completes the configured higher profiles |
| Explicit request | At any risk level |
| Selected Quality Visuals | New pages or frontends and substantial visual redesigns, using `VISUAL_AUDIT.md`. A high average score cannot offset a baseline failure or missing required evidence |

A routine local build, install, packaging step or version bump inherits the risk of the change it delivers. Changes to build, signing, deployment, migration, rollback, security or release behavior are classified on their own impact.

## Expected behavior

Establish what should happen before reading the implementation, in this order: acceptance criteria and explicit user intent; public contracts, schemas, migrations and compatibility promises; `MAP.md` boundaries and invariants; project `TESTING.md` risks and known gaps; behavior shown by existing tests, fixtures, releases or production evidence. Trace each material criterion and affected risk to at least one item of evidence.

## Risk levels and required evidence

Use the highest applicable level. When uncertain between two, use the higher until evidence justifies lowering it.

| Level | Applies to | Required evidence |
| --- | --- | --- |
| Critical | Possible data loss, security or privacy breach, wrong financial behavior, irreversible migration, authentication or authorization, privileged helpers or OS safety, encryption, payment, destructive operations, production deployment or signing, release rollback | Focused tests including failure paths; full verification; contract, integration, migration, recovery or security tests as applicable; independent examination of rollback and operational failure; required platform or manual evidence |
| High | Public API or IPC, persistence, concurrency, background lifecycle, external-provider parsing, entitlements, build or packaging logic, cross-platform behavior, broad shared components, agent instructions | Focused tests including boundaries and negative cases; full verification; relevant integration or contract tests; explicit residual risk |
| Normal | Ordinary feature logic with contained impact and a reversible failure | Focused tests; changed-scope verification; regression coverage for affected behavior |
| Low | Isolated copy, comments, formatting, static style or metadata with no behavior, data, build, release, localization-contract, legal, accessibility, billing, security or agent-instruction effect | One focused visual, static or targeted confirmation |

## Audit rules

- **Exact scope.** Audit the packet's `candidate_commit` against its `base_commit`. When the checkout differs, use a clean checkout of the candidate. A packet for uncommitted changes is provisional and cannot satisfy a required gate.
- **Completeness.** One defect sufficient for `FAIL` does not end the audit. Finish every applicable in-scope activity and report each distinct evidence-backed issue. If one activity is blocked, continue the rest and name the untested area. Stop early only when a genuine blocker prevents reliable examination, or continuing would need unauthorized destructive, external or out-of-scope action.
- **Tests must be able to fail.** A required test has to detect the defect or missing behavior it is there for. Executing changed lines is not enough, and there is no universal coverage target.
- **Bug fixes need a regression test** unless automation is technically impossible. Then record the manual procedure, reason, owner and residual risk.
- **Never rerun a flaky test until it passes.** A flaky required test makes the audit `BLOCKED` or `FAIL` according to its product impact. Quarantine needs an owner, reason, replacement coverage and expiry date.
- **Default verification is deterministic and offline.** Live providers, production services, credentials, hardware, signing, notarization, purchases and destructive environments need explicit authorization and separate evidence.
- **Look beyond function.** Where the change can affect them, examine performance and resource use, recovery, accessibility and keyboard use, and platform, browser, locale, time zone and data compatibility.
- **Formatting preferences are not findings** unless they affect correctness, maintainability, accessibility or an enforced project rule.

## Entry and exit

Begin only when acceptance criteria and the exact scope are available, the builder has finished and run the required profiles, and missing dependencies and sensitive areas are known.

Return `PASS` only when every criterion has evidence, required profiles pass independently, no critical or high finding remains, required regression tests exist and demonstrate the behavior, the audit left the worktree unchanged, and untested areas and residual risk are stated. Return `BLOCKED` when a required environment or artifact is unavailable. Return `FAIL` when the change or its evidence is inadequate.

Each finding needs a stable identifier and severity, a behavior-focused title, file and line when available, environment and preconditions, the reproduction or failing check, expected and actual result, impact with the violated criterion, and the required action rather than a speculative rewrite.
