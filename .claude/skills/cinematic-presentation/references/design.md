# Stage design

Honor the user's chosen identity. Default to a dark stage (#101010), near-white ink (#f2f2f2), legible secondary text and one accent. Keep a light mode for bright rooms and print. Check both themes on the actual projector when possible.

Use semantic tokens for background, surface, ink, muted text, accent, and rule. Update roles together when theming. Photos, map tiles, and status colors retain meaning. Consolidate the current system rather than accumulating overrides from past themes.

Starting ranges at 1280×720: 48–80px display titles, 32–52px section titles, 22–28px body text. Adapt to room and content. Essential evidence cannot depend on tiny footnotes. Use system fonts or licensed local fonts, a network-independent fallback, and a Korean-capable stack.

Give each slide a visual center. Let evidence determine composition: statement, oversized number, aligned comparison, process diagram, image, map pair, or product capture. Avoid identical cards for every idea. Keep labels close to evidence. Korean copy benefits from `word-break: keep-all` with overflow wrapping for long identifiers.

Handle short viewports separately from narrow ones. Permit reachable reading scroll rather than clipping content. This fallback does not certify projector fit; redistribute stage content if it overflows at the intended size.

Print all slides on separate pages with legible ink and no controls. Motion-only information needs a complete static state. Iframes, videos, and canvas need stored captures or equivalent readable diagrams when present. Print to PDF is not editable PPTX output.
