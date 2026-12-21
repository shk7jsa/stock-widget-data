# Browser runtime

## Navigation and focus

Keep one active slide with stable direct-link IDs. Previous/next clamp at boundaries; browser back/forward selects the matching slide. Shortcuts ignore inputs, editable content, open dialogs, controls consuming the same keys, modifier chords, and iframe focus. Preserve native button/link activation.

Optional background clicks exclude controls, labels, links, details, frames, selection, and drags. Selection suppression belongs only to presentation prose. Preserve the context menu unless right-click navigation is requested.

On navigation, move focus from the departing slide, make inactive slides inert, and focus the new heading. Pointer navigation should not leave a distracting outline; actual controls keep visible keyboard focus. Dialogs restore focus. Audience-visible notes are not a private presenter display.

## Presentation timing

Use the [K-Explorer presentation](https://korea-explorer.vercel.app/presentation/) as the default pacing reference for new decks. These are final playback times. The general chapter effects already include the source's 1.5× duration and delay multiplier. Do not multiply the values again.

| Scene | Start | Duration | Behavior |
| --- | ---: | ---: | --- |
| First word | 50 ms | 550 ms | Reveal through a mask with a 12 px lift. |
| Reel | 1,400 ms | 2,824 ms | Roll continuously to the title with `cubic-bezier(.25,.55,.3,1)`. |
| Title | 4,424 ms | 1,900 ms | Tighten the spacing for a general title. Use a wordmark fold only where the spelling supports it. |
| Tagline | 5,924 ms | 1,200 ms | Fade in one short line. |
| Shutters | 6,424 ms | 2,600 ms | Start the film behind the panels. Open with `cubic-bezier(.65,0,.35,1)`. |
| Cover | 6,824 ms | 2,200 ms | Fade in the cover copy. Bring in controls at 7,224 ms. Finish together at 9,024 ms. |

On manual slide navigation use a 320 ms opacity transition with 8 px directional offset and easing `cubic-bezier(.2,.65,.25,1)`. Keep headings and live demo frames still during subsequent evidence reveals. Choose one supporting sequence per slide. Use `cubic-bezier(.16,1,.3,1)` for entrances. Use a 240 ms fade for progress or an eyebrow, and 360 ms with a 150 ms offset for an answer after a question.

- The starter reveals `.story-list > li` or `[data-step]` items from 9 px below over 630 ms with 82.5 ms between starts. Use one selector per item.
- Three `.pipeline > div` nodes rise 10 px over 350 ms starting at 650, 850 and 1,050 ms. If a diagram has a separate introductory stem, draw it at 250 ms for 250 ms, then start its branches at 450 ms in 200 ms steps.
- Put `data-count` on a child containing only the final nonnegative integer, keep the unit outside it, and expose the final value and unit as an accessible label. All counters share a 1,500 ms clock with progress `t * (2 - t)`. If adding bars, use that same clock. Preserve decimals, dates, identifiers and qualified results as static text.
- For a multi-day route, draw each normalized path over 1,350 ms starting at 375 ms with 210 ms between starts. Keep the map and labels stationary.

The opening overlaps the speaker's first line. Budget the full sequence once. If time is tight, shorten or omit it by agreement with the brief. Avoid slowing the rest of the talk to match it.

## Motion lifecycle

Effects belong to the active slide. Track animations, animation-frame IDs, timers, media, and observers. Cancel on exit, hidden tab, print, teardown, and runtime reduced-motion changes. Restore readable final states; stale callbacks cannot act on another slide.

Progressively enhance visible content. Animate from an offset/transparent state to a readable base state; do not permanently hide content awaiting JavaScript. Counters and bars share a timeline while assistive text exposes final values without announcing every frame.

Prefer opacity and transforms. Keep a live demo's frame stable when the audience must track internal actions. Canvas/3D needs static fallback, bounded resolution/pixel ratio, and cleanup. Reduced motion shows completed diagrams and posters without automatically fetching decorative video.

## Embedded demos, when requested

Use live interaction only when it benefits the argument and its network delay fits. Labeled saved captures or deterministic fixtures are easier to rehearse. Identify the mode and provide a fallback. Never call a prepared result a live AI response.

Isolate demo storage from real accounts. Lazy-load frames. Check both `event.origin` and `event.source` for received messages; send to a specific origin. Leaving a slide pauses demo media and cancels deck automation, but does not automatically suspend every app request.

A static deck does not require a backend, authentication worker, paid generation call, or hosting account because the original project used one.

## Next.js and portable playback

The default generated project uses Next.js App Router with static export. The server renders the editable slide HTML into React elements, while one browser runtime handles the presentation controls and Web Animations API. All slides are available on the same route, so slide changes need no fetch or remount. The portable HTML uses the same runtime and local media. Keep this source of truth synchronized when adding graphics or layouts. Run npm run build after edits and serve out/ with a static HTTP server for exported-app checks. The adjacent root index.html can be opened directly without a server. A static export is also suitable for optional static hosting.
