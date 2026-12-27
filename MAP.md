# Quality Code project map

Last verified: 2026-12-27

## Product boundary

A Python bootstrap/verification toolkit and two composable public AethDesign standards: Code and Visuals. Quality Swarms is maintained separately. Canonical policy fragments: `assets/modules/`; `assets/project/AGENTS.md` is their generated full composition. `scripts/build_standard_packs.py` produces deterministic instruction-only ZIPs in `docs/downloads/`. Canonical engine: `scripts/quality_code.py`; installer: `scripts/install.py`; templates: `assets/project/`. Public explanation: `README.md` and `docs/`; `docs/index.html` is the static branded reader edition. The benchmarks live in the separate `quality-code-benchmarks` repository; `docs/benchmarks/` keeps redirects only for the seven gallery home pages. No production service or customer data.

## Runtime flow

CLI arguments → project detection → template merge or TOML routing → local verification / JSON audit packet. Installation → global agent instruction blocks / skill copies / launcher symlink.

## Ownership

AethDesign maintains the standard and public edition. `scripts/` owns behavior; `assets/` owns project defaults; `references/` and `SKILL.md` own independent review instructions; `tests/` verifies contracts. `.quality/quality.py` is a generated copy of the engine and must match it.

## Contracts and state

CLI subcommands: init, adopt, upgrade, validate, verify, context, audit-packet, check-audit. TOML configuration version 1, standard version 3. Audit result schema version 1. Optional `quality_modules` selects policy; absent means all. Explicit selection replaces; unflagged upgrade preserves. One managed block/foundation per composition. `audit-packet` binds a review to exact base and candidate commits; `--working-tree` packets are provisional. `check-audit` validates a verdict against its packet. `.quality/visuals.md` holds the on-demand visual baseline and `.quality/policy.json` the checksums `validate` uses to report edited policy. `audit-packet --visual` declares the selected visual gate without altering code risk. Project instructions preserve unmanaged text; map/testing merges preserve existing sections. Installer updates home configuration and creates a checkout-linked launcher.

## Security, privacy, and safety

Verification runs configured executables with user permissions. No sandbox. Preserve existing content and refuse an unmanaged wrapper. Do not publish private paths, credentials, local settings, or customer data. Installer is not transactional; document its writes and collision behavior.

## Change invariants

- Highest specific matched risk wins; fallback covers unmatched paths.
- Missing required evidence is not a passing audit.
- Builder verification cannot replace required independent review.
- Public installers, project templates and download packs compose Code and Visuals only. An explicit selection is required to migrate a project that still contains managed Swarms instructions.
- Keep engine/local copy and schema/template copy identical.
- Distribution copies retain LICENSE and exclude Git history, local state, tests, and public documentation.

## Verification

`./quality validate` checks structure. `./quality verify full` runs offline stdlib unit/integration tests, distribution synchronization and documentation checks, and Git whitespace checks. Fast runs parity plus the audit-gate, installer and pack tests. Changed runs the whole suite. Release uses the full profile; it performs no remote writes.

For staged editorial changes, `./quality verify docs` uses Git metadata and selected copy only. Hosted CI uses the same eligibility check before the full matrix. Use the scoped editorial exception in `AGENTS.md` only after the docs checker passes. Mixed changes and unproven scope run the full matrix.

## Do not edit casually

Bootstrap, upgrade, installer, configuration defaults, agent policy, and CI affect preservation or public behavior. Independent audit required. Public publication is explicitly authorized by the repository owner for this initial edition.

## Context routing

`.quality/quality.toml` routes tooling and instructions to high risk and CI to critical risk. Default documentation is normal. Audit packets are temporary handoffs outside committed source.
