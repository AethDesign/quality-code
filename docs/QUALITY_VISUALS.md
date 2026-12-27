# Quality Visuals by AethDesign

A starting frontend and landing-page baseline, informed by annotated ServiceFlow examples. It is not an exhaustive design system, an authorship detector, or evidence that the earlier benchmark designs satisfy it. Frozen benchmark outputs and grades remain unchanged.

The authoritative [visual module](../assets/modules/visuals.md) supplies the rules. Adopted projects receive it as `.quality/visuals.md`, and agents read it only for work people can see. The [independent visual audit protocol](../references/VISUAL_AUDIT.md) defines evidence, findings and correction. [Download the instruction pack](downloads/quality-visuals-by-aethdesign.zip) or [choose a composed selection](MODULES.md).

This is a working baseline. The exploratory visual trials exposed generic compositions and gaps between reviewer verdicts and design quality. They have yet to demonstrate reliable design improvement. See the [visual research and limitations](RESEARCH.md#visual-quality).

| Avoid | Build instead |
| --- | --- |
| Slogan eyebrows that restate a heading | Specific headings; labels only when they add needed context |
| Arrows on every redirect, decorative icons/numbers | Meaningful affordances and genuine sequences |
| Default boxes around objects, actions and fields | Unboxed content and integrated controls; purposeful, proportionate containers |
| Automatic light/dark bands and contrasting backplates | An uninterrupted canvas; surface changes justified by the actual experience |
| Reassurance bands, generic process/FAQ/closing sections | Content that resolves a decision or enables an action |
| Oversized gaps and repeated CTAs filling thin pages | Deliberate rhythm and proportionate useful content |
| Generic slogans, unrelated artwork, fabricated trust | Business-specific language, relevant imagery and verified facts |
| Authored UI prose with em/en dashes | Ordinary punctuation |
| Happy-path desktop screenshots as completion evidence | Desktop/mobile composition, relevant states and working interactions |
| Missing ownership/privacy links or invented legal details | Accurate relevant information based on the actual business/data/deployment context |

New frontends/pages and substantial redesigns require fresh independent visual review. Declare that scope with `./quality audit-packet --visual --base <start commit> --criteria "Observable product and visual outcomes"`; instruction-only users supply the raw scope and evidence directly. Actual scope governs even when the flag is omitted. Isolated low-risk copy/static-style changes retain their focused builder lane.

Every observed weakness is classified as a baseline violation, justified treatment, preference or missing required evidence. Known violations cannot remain only in scoring commentary. Findings need the requirement, screen, viewport/state and observable evidence. Blocking baseline issues must be fixed, re-rendered and independently re-reviewed before completion. An average score cannot conceal blockers. Missing required render, interaction or review evidence is BLOCKED. Legal/privacy requirements depend on the actual context; agents must not fabricate business facts to clear a gate.

Purposeful whitespace, useful cards, necessary category labels, genuine numbered steps and deliberate brand expression remain valid. User-approved exceptions must be explicit. The standard should improve judgment rather than replace one generic template with another.

## Choose the composition before polishing

New frontends and substantial redesigns require a short product-grounded design basis before implementation, a credible alternative considered against the actual task, and an early rendered desktop/mobile hierarchy check. These are concise working evidence, not multiple full builds or a novelty quota. Review concept/product fit separately from functional correctness.

For a full remake, additionally reconsider information order, composition, copy and the visual system. Existing capabilities and permissions remain contracts; existing section templates do not. A new palette, font and photograph alone do not establish that the request was fulfilled. Familiar structures can remain when the content/task justifies them.

The reviewer compares original/final desktop and mobile views, examines repeated patterns across the whole page and records separate evidence for functionality, baseline content/composition and remake intent. Changing filler to sentence case or calling decorative arrows consistent navigation does not resolve the underlying issue. Missing required comparison evidence remains BLOCKED.

[Why the first ServiceFlow remake improved but remained generic](VISUAL_REMAKE_REVIEW.md) records the observed omissions, owner feedback and limits. This policy follow-up does not regrade the frozen experiment or demonstrate that the revised rules improve future outputs.

## Positive design and practical review

Ground visual decisions in verified product characteristics and available assets. Choose content before containers; use coherent type/color/spacing roles and purposeful, accurately represented imagery. Inspect enlarged text, layout-change widths, focus, form retention and real recovery. Review focal hierarchy, alignment, rhythm and substance separately from mechanical compliance. Quiet utilities and typography-led pages remain valid; there are no compulsory image, animation, font or novelty quotas.

[Research and adoption decisions](VISUAL_SOURCES.md) records pinned sources and limits. Automated checks support review and cannot establish design quality. Reuse valid unchanged evidence, batch related checks and recheck affected states after changes; screenshot or packet volume is not a quality target.
