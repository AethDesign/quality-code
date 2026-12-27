# Getting started

Start with Quality Code and Quality Visuals. Pass `--modules code,visuals` when creating or adopting a project. See [module options and instruction-only downloads](MODULES.md). Upgrades preserve the existing selection unless you explicitly change it.

## Try the toolkit without changing your agent configuration

From this repository, run `python3 scripts/quality_code.py init /path/to/new-project --modules code,visuals` or `python3 scripts/quality_code.py adopt /path/to/existing-project --modules code,visuals`. Adoption preserves existing documentation sections; tailor them to the product before behavioral work.

Use `./quality validate` for structure and for warnings about edited policy or profiles that test nothing, `./quality context <paths...>` for routing, and `./quality verify <profile>` to run the configured commands. Verification profiles are `fast`, `changed`, `full`, and `release`. Detected commands are conservative starting points, not a complete test strategy.

## Install the global agent bootstrap

Review `scripts/install.py` first. Then, from the repository:

```sh
python3 scripts/install.py --modules code,visuals
```

The installer:

- merges a marked bootstrap block into `~/.codex/AGENTS.md` and `~/.claude/CLAUDE.md`;
- copies LICENSE and the toolkit’s distribution files into each agent’s `skills/audit-code-change` directory;
- sets Claude’s `skillOverrides.audit-code-change` to `name-only`;
- creates `~/.local/bin/quality-code` as a symlink to this checkout’s CLI.

Keep the checkout at a stable location. Moving or deleting it breaks the launcher. Existing instruction text outside the managed block is retained. Skill copies are refreshed on reinstall; do not use them for local edits. The installer is not transactional: a later collision can leave earlier changes applied. Back up your existing agent configuration before installation.

You can inspect installation in an isolated directory first:

```sh
python3 scripts/install.py --modules code,visuals --home /tmp/quality-code-demo-home
```

The generated global blocks instruct agents to run `quality-code init .` for new projects and `quality-code adopt .` for projects missing `.quality/quality.toml`. The selected modules set the defaults for new projects. The globals also require checking the installed template before implementation and upgrading stale managed project instructions. Reinstall refreshes both blocks while preserving surrounding user instructions; malformed global markers are rejected before either global instruction file is written.

## Invoke the audit skill

After required builder checks pass, commit the change and generate a packet. `--base` is the commit the task started from:

```sh
./quality audit-packet --base BASE_COMMIT --criteria "Observable acceptance criteria" > /tmp/quality-audit-packet.json
```

The packet names the exact base and candidate commits. `--candidate` selects a commit other than HEAD. Uncommitted and untracked files are listed as excluded and are not part of the review. `--working-tree` makes a provisional packet for uncommitted changes, which cannot clear a required review.

Use a fresh agent and explicitly invoke `$audit-code-change` in Codex or `/audit-code-change` in Claude Code. Give it the packet, repository root, and raw diff scope. The CLI does not start the agent. For selected Quality Visuals new/substantial frontend scope, use `--visual` to declare its independent gate even when code risk is normal. Low/normal code-only voluntary reviews use `--force`. Scope requirements apply even if the flag is omitted.

Save the auditor's JSON and check it against the packet:

```sh
./quality check-audit /tmp/quality-audit-result.json --packet /tmp/quality-audit-packet.json
```

| Exit | Meaning |
| --- | --- |
| 0 | A valid `PASS` for this packet's exact commit |
| 1 | A valid `FAIL` or `BLOCKED` |
| 2 | The result is malformed, covers another scope, or claims a pass without the required profiles |

The check compares what the auditor recorded with the packet. It cannot prove that the auditor ran the commands.

## Upgrade an adopted project

```sh
python3 /path/to/quality-code/scripts/quality_code.py upgrade --dry-run /path/to/project
python3 /path/to/quality-code/scripts/quality_code.py upgrade /path/to/project
```

The dry run stops on the same migration problems and file collisions as the real upgrade. Otherwise it lists every file that would be created, updated or removed, with line counts. Add `--diff` for the full text differences. Supported TOML assignment formatting, including inline comments, is retained; unsupported formatting is rejected before managed files are written. For an existing Swarms-enabled project, the public CLI requires an explicit module selection before replacing the managed policy. Review the [migration options](MODULES.md) first. Upgrade refreshes managed instructions, `.quality/visuals.md`, the local engine, wrapper, schema, and accompanying license; it retains configured commands and custom map/testing sections. Review the diff afterward.

## Custom routing

See [the example route](../examples/risk-route.toml). Add project-specific paths, meaningful test references, and valid map section names. The catch-all route is a fallback; more specific routes determine matched risk. When several specific routes match, the highest risk wins.

## Platform support

The toolkit requires Python 3.11+ (`tomllib`) and Git. The wrapper targets POSIX shells; CI covers Ubuntu and macOS. Direct Python invocation is possible on other systems, but Windows integration and global agent paths are not validated here.

For editorial changes to this public repository, stage the intended files and run `./quality verify docs`. See the [verification evidence](../TESTING.md#editorial-verification) for eligibility and full-suite routing.
