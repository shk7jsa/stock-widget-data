---
name: cinematic-presentation
description: Turn a topic, research notes, dataset, paper PDF, DOI, website URL or repository into a complete Next.js cinematic presentation with sourced slides, speaker notes, timing, a photorealistic cover film and a portable HTML version. Use for new talks, capstones, research presentations or refinements to existing web decks.
metadata:
  version: "1.3.0"
---

# Cinematic Presentation Skill

Turn a project's actual evidence into a presentation a person can deliver. Use the existing deck when one exists; use the bundled Next.js and HTML starter for a new deck. The generated Next.js App Router app uses static export and a portable HTML copy. No paid model or hosting service is required.

## Establish the brief and evidence

For every new talk read [intake.md](references/intake.md). A single topic, attachment or link is a complete request. Open and analyze the supplied materials using the host's tools. Infer missing preferences, state defaults in the plan, and proceed through media generation and delivery without waiting for a filled form or approval of an outline. Ask only when no meaningful input is accessible. Never invent measurements.

Inspect the implementation and artifacts before writing technical or performance claims. Source code and recorded measurements outweigh stale README history. Separate implemented behavior, illustrative data, observed results, and future work. Keep source links and methodological limits near the evidence or in linked notes.

Read [narrative.md](references/narrative.md) for the story and script, and [evidence.md](references/evidence.md) for statistics, AI results, benchmarks, or maps.

## Build the argument before effects

Write a slide plan with each slide's claim, evidence, allotted seconds, and spoken text. A useful arc is problem → evidence → solution → mechanism → result → limits → close; merge or omit stages to fit the project. Avoid turning each repository module into a slide.

Give each slide one takeaway. Put large comparisons, diagrams, or product evidence on stage; place details in readable notes or an appendix. Notes in the starter appear on the audience's screen.

Budget speech, media, transitions, and demo delays together, leaving contingency inside the limit. Call the sum an allocation until a rehearsal measures delivery. Keep `CONTENT.md` as the slide/evidence plan and `SCRIPT.md` as the spoken script, synchronized with actual IDs and durations.

## Implement

For a new talk, use the plan and `scripts/build_talk.py` workflow in [intake.md](references/intake.md). Run the builder yourself, then install dependencies and run `npm run build` in the generated project. Verify the actual Next.js preview. Keep the internal plan out of the user's input requirements. For a custom layout use `scripts/scaffold.py` and replace every example claim, asset, note and timing. Edit existing decks in place without overwriting unrelated work.

Read [design.md](references/design.md) before composition and [runtime.md](references/runtime.md) before navigation, animation, video, canvas, or embedded demos.

For a new deck or a requested opening redesign, follow [opening.md](references/opening.md). Replace the example topics and artwork. Automatically generate a topic-specific photorealistic scene and integrate it via the builder. For existing covers use `scripts/build_cover.py` directly. Report whether the source is real footage, generated video or an animated still. Include the 9.024-second opening in the first slide's allocation. Respect static/no-media requests. Do not replace an existing opening during unrelated edits.

Start new decks in dark mode with a light toggle and light print output. Follow the KoreaExplorer timing in [runtime.md](references/runtime.md#presentation-timing). Keep headings fixed and animate supporting content. Honor explicit theme preferences and preserve existing designs. Choose one expressive device that supports the story, such as a typographic opening or synchronized diagram reveal. Preserve chart scales, geographic projections, source data, and semantic colors.

Default content remains understandable without completing an animation. Controls and text entry retain native behavior; background clicks must not swallow links, form input, selection, or drag gestures. Navigation stays manual unless automatic playback is requested. A timer does not imply automatic advancement.

## Verify and deliver

Run the structural audit:

```sh
python3 <skill-directory>/scripts/audit_deck.py <output-directory>/index.html
```

It checks local HTML references, unique IDs, per-slide headings/notes, and positive duration allocations. Its seconds are planned, not measured. It cannot establish visual quality, factual accuracy, or browser behavior.

Inspect the rendered deck at the presentation size, a short laptop viewport, and a narrow screen when available. Check navigation, interactive controls, rapid re-entry, reduced motion, print, notes, media, and offline dependencies. Use [review.md](references/review.md) for relevant checks. If browser access is unavailable, report that limit and do not call the deck visually verified.

Deliver the Next.js project, its static export in `out/`, the directly openable `index.html` with its adjacent assets, speaker script, evidence links, preview command, and verification results. Tell the user if the Next.js build could not be completed. Publishing and paid services follow the user's authorization; invoking this skill alone does not request them.
