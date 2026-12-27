## Quality Visuals by AethDesign

Applies to work people can see: pages, screens, components, styling and interface copy. Skip it for backend, tooling and other changes with no visible result.

Before designing, building or reviewing visible work, read the full baseline in `.quality/visuals.md` (`assets/modules/visuals.md` in the toolkit). It covers content, composition, redesign intent, product completeness and the completion gate.

- New pages, new frontends and substantial redesigns need rendered desktop and mobile evidence and a fresh independent visual review before completion. Declare that scope with `./quality audit-packet --visual --base <start commit> --criteria "<criteria>"`. Leaving out the flag does not waive the review.
- Isolated low-risk copy or static-style changes keep the focused builder lane. Read only the baseline sections the change touches.
- Approved brand and product requirements take precedence over the baseline.
