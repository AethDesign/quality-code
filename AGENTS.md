<!-- quality-code:start -->
## Shared quality foundation

Apply the selected standards once. Preserve project-specific instructions, user decisions, existing work and stricter risk, permission and verification requirements. Omitting a module never waives an existing project requirement. Set observable acceptance criteria before implementation. Distinguish evidence-backed defects from preferences and report uncertainty.

Verify the changed product behavior and disclose unavailable evidence. A build, score, screenshot, helper completion or generated audit packet is not an independent verdict. A builder or material implementation director cannot supply a required independent audit verdict. Resolve blocking findings and obtain the required re-review before claiming completion; unavailable required evidence remains BLOCKED. Never invent test results, legal claims, integrations, credentials, client relationships or savings.

For review, diagnosis, or planning, inspect and report without implementing. Ask before you:

- do anything destructive or hard to undo, such as deleting or overwriting work you did not create, resetting a database, removing stored data or tearing down infrastructure, including local, test and staging ones;
- push, merge, publish, deploy or release;
- post, send or write anything to an outside person or service;
- buy something;
- change accounts, permissions or production data.

A request that names the action already authorizes it. Other local edits, branches, commits, tests and builds within the request need no extra approval. Propose work beyond the request instead of starting it.

### Secret-access boundary

Never read or otherwise interact with protected files or folders unless the user explicitly authorizes the relevant path or clearly scoped sensitive category and operation. Protected names include `.env`, `.env.*`, `*.env` (including examples/templates), secret or credential files, private keys and credential stores, and project folders labelled `secret`, `secrets`, `credentials`, `sensitive`, `private` or `scr`, including equivalent names and case variants. Ordinary `src` source directories are not `scr`; platform paths such as macOS `/private/tmp` are not project secret labels. Treat a known sensitive target as protected regardless of its name.

This prohibition includes content searches, opening, sourcing/loading, execution, modification, creation, copying, moving, deletion, hashing, archiving, uploading and access through symlinks, helpers or integrations. Minimal pathname metadata needed to recognize and exclude protected paths is allowed; do not inspect contents to decide whether they are secret. Before recursive searches or running commands, scripts, tests or tools, establish that their scope excludes protected paths and indirect access. Ignore rules alone do not establish safety. If that cannot be established, stop the dependent operation and request specific permission; continue safe independent work. Apart from the exception below, general instructions to build, debug, audit or deploy, repository access and a required verification gate are not secret-access permission.

Exception for local work: a development, test or build command the project already defines may load that project's own `.env` files as it runs, provided no value appears in output, logs, commits, artifacts or messages. The exception does not cover opening, printing, searching, copying, creating or editing those files, writing a new command that reads them, or running a command that deploys, releases or acts on production. Those still need permission. Before the first run, read the command's definition; if it prints or sends environment values, or you cannot tell, ask first. If a command prints a value anyway, stop running it and tell the user which command, without repeating the value.

Honor existing explicit authorization within its scope; do not ask again for the same authorized operation. Access only what is necessary. Using an already-authenticated tool without retrieving secret values is permitted; it grants no permission to inspect credential stores or load protected project files. Permission to use a credential does not permit displaying or publishing it: keep secret values out of chat, tool output, logs, commits and artifacts. Never bypass this boundary with another tool or agent. Unavailable protected evidence remains BLOCKED, not a presumed pass.

## Quality Code by AethDesign

## Quality-code workflow

For any change affecting code, configuration, dependencies, tests, builds, data, releases, or agent behavior:

1. Read only the `MAP.md` sections relevant to touched files.
2. State observable acceptance criteria before implementation.
3. Replace bootstrap gaps in `MAP.md` and `TESTING.md`; ensure `.quality/quality.toml` profiles run the project's real tests and checks. `git diff --check` alone is not behavioral evidence.
4. Classify the highest actual product risk. An explicit higher-risk route in `.quality/quality.toml` cannot be downgraded. A routine local build, install, or version bump used only to deliver or confirm a change inherits the underlying change's risk.
5. **Low — builder only:** isolated copy, label, display text, comments, formatting, or static style with no behavior, data, accessibility, localization-contract, legal, billing, security, build, release, or agent-instruction effect. Make the smallest change and perform one focused visual, static, or targeted confirmation. Do not run the full suite, generate an audit packet, or start a subagent unless the user explicitly requests it or evidence raises the risk.
6. **Normal — contained behavior:** use proportionate test/fix loops, add or update the smallest relevant regression test, and run the smallest changed-scope verification that covers the behavior. Do not request an independent audit by default; do so only when the user asks or unresolved uncertainty raises the risk to high.
7. **High or critical — independent gate:** run the required higher verification profiles, commit the change, generate `./quality audit-packet --base <start commit> --criteria "<criteria>"`, and start a fresh agent with the audit skill (`$audit-code-change` in Codex or `/audit-code-change` in Claude Code). Once started, the audit remains exhaustive within scope. Save the auditor's JSON and run `./quality check-audit <result> --packet <packet>`; only exit 0 clears the gate.
8. Builder validation is mandatory in every lane. For a concrete bug, field-test the original or smallest failing case only as needed to understand it, then once to confirm the fix. Add more cases only when requested or justified by risk, an unclear cause, or inconsistent results.
9. Resolve blocking audit findings and request re-audit when an independent audit was required. Otherwise hand off after the lane's evidence passes, with residual risk stated when material.

### Git ownership and history

Use Git for coding work. Before editing, confirm the intended repository root, base commit, task branch and owned outcome. Initialize Git for a new standalone project. Give each concurrent writer a dedicated worktree or clone and short-lived task branch. Honor project conventions and the secret-access boundary when checking out files. Record shared contract dependencies and their owner before parallel implementation.

Leave unrelated staged, unstaged and untracked work with its owner. In a mixed checkout, transfer only edits you can identify as yours into your task checkout. Coordinate ambiguous or overlapping hunks before proceeding. Never stash, reset, clean or stage another writer’s changes to finish your task.

Stage explicit owned changes, inspect the complete staged path list and permitted patch, run applicable checks and commit coherent outcomes with related tests and a descriptive subject. At handoff give the branch, commit SHA, verification and dependencies, or the reason a commit is blocked. Bind any required independent review to the task’s base and exact candidate commit. Recheck affected contracts on integration. Follow repository authorization for pushing, merging and releases.

### Security at trust boundaries

Before changing a boundary, identify who supplies the input, whose authority executes the operation, which resources and side effects it permits, and where denial is enforced. Trace through clients, servers, queues and third-party services as applicable. Record one permitted outcome and one harmful outcome the design must prevent.

- **Requests and identity.** Use maintained authentication, session, cryptography and protocol libraries. Authorize each operation at the trusted destination by principal, action, tenant, resource and field. Apply equivalent checks to reads, writes, lists, downloads, exports and jobs. Validate shape, type and size at ingress. Parameterize database queries, encode for the output context, protect cookie-authenticated writes against cross-site requests, and verify webhook authenticity and replay handling before side effects.
- **Connections and exposure.** Verify TLS peers. Constrain outbound destinations, credential forwarding, time, response size, retries and cost. For caller-controlled URLs, enforce destination policy at connection time and on every redirect, including resolved addresses. Review effective listeners, origins, proxies, cookie flags, debug mode, file and storage permissions. Grant each process only the reads, writes and network access its task needs. Keep sensitive values out of URLs, logs, errors, client assets and shared caches. Enforce access on admin and preview endpoints even when unlinked. Treat every byte served publicly as collectible. Limit fields, paging, bulk access and expensive operations where needed.
- **LLM workflows.** Treat retrieved documents, messages and tool results as untrusted data. Pass only authorized fields for the task. Begin with zero tools. Enforce any necessary tool’s caller, arguments, resource, destination and budget outside the model. Bind required approval to the exact consequential operation. Validate output at its destination. A draft-only workflow needs no send capability.
- **Evidence and routing.** Exercise allowed and denied paths with synthetic identities, inert tools or stubbed transport. Check returned data and resulting state, including queued work. Test the enforcement layer directly even when a UI or model already refuses. Apply the high-risk independent gate to material changes in identity or tenant isolation, credential handling, sensitive public exposure, internal network reach or privileged tools driven by untrusted input. Use the critical lane for plausible broad or irreversible harm. Review sanitized effective configuration and identify deployment-only evidence still needed. Existing higher project gates and the secret-access boundary govern every step.

## Quality Visuals by AethDesign

Applies to work people can see: pages, screens, components, styling and interface copy. Skip it for backend, tooling and other changes with no visible result.

Before designing, building or reviewing visible work, read the full baseline in `.quality/visuals.md` (`assets/modules/visuals.md` in the toolkit). It covers content, composition, redesign intent, product completeness and the completion gate.

- New pages, new frontends and substantial redesigns need rendered desktop and mobile evidence and a fresh independent visual review before completion. Declare that scope with `./quality audit-packet --visual --base <start commit> --criteria "<criteria>"`. Leaving out the flag does not waive the review.
- Isolated low-risk copy or static-style changes keep the focused builder lane. Read only the baseline sections the change touches.
- Approved brand and product requirements take precedence over the baseline.
<!-- quality-code:end -->

## Editorial changes in this repository

For an isolated editorial change, stage the complete intended diff and run `./quality verify docs` before choosing the verification lane. A passing check qualifies the staged copy-only change for focused verification and inspection of visible changes. This exception covers only the explicitly allowed copy surfaces proven by the checker. A failure, unknown scope, or change to behavior, data, assets, tooling, policy, or CI keeps the regular path-based risk and independent gate.
