# From a brief to a topic opening

For a new deck, create the opening at authoring time. The browser only reads local files. The starter is a working example, so copying it alone will leave the sample artwork in place.

## Pick the words and the shot

1. Extract the audience's problem, the project's action and the outcome from the brief or source. Use three to six short terms in the talk's language, ordered to lead into the title. Honor supplied keywords. Avoid an unsupported outcome or a generic list of technologies.
2. Set the first slide's `data-topics` to these terms separated by `|`. Set its `h1` to a short stage title. The reel appends the title automatically. Replace the sample `data-tagline` with one short supporting line or remove it. Keep the title legible on one line in the reel. For example, a campus seat finder might use `공강|도서관|빈자리|실시간 지도` and the title `지금, 어디에 앉을까?`.
3. Translate the central idea into a concrete scene. For the seat finder, use a reading room at dusk with a single sunlit empty chair on the right. For a recycling sorter, use a conveyor carrying a single separated material. Do not generate screenshots, test results, or purported documentary evidence.
4. Use the requested brand, palette and art direction. Default to a near-black background with a clearly lit subject. Compose a landscape 16:9 image with a quiet left 45% for live HTML type, a clear focal point around 70% across and enough edge clearance for a 6.4% camera move. Avoid text, logos and watermarks inside the illustration. Inspect the result and revise the composition if it obscures the title.

## Make the media

Derive a scene from the main finding or central question even when the user says nothing about the cover. A study of heat in urban streets could show sunlight passing through a tree canopy over asphalt. A paper on satellite imagery could show an optical instrument in a clean room. Use a single plausible place and activity. Keep unpublished details out of the prompt.

1. Honor a supplied clip, photo or explicit style, static or no-media preference. Otherwise, when an authorized video generator is available, invoke it for a photorealistic, silent, continuous 8-second shot. Use subtle natural subject motion, a stable camera or slow tracking, matching start and end poses, and no cuts. Save the clip locally. Check the first, middle and last frames for artifacts. Do not assume paid credits, send private files to a provider or require a specific service.
2. If video generation is unavailable, use the host's image generator to make a photorealistic still. Describe the subject, setting, lens, natural light, physical materials and the 16:9 framing above. Exclude text, watermarks, logos, synthetic charts and graphic overlays. Save and inspect the file, then render an 8-second camera move locally. A user-supplied or appropriately licensed, relevant photo can also serve this purpose. Record the credit, license and URL where applicable.
3. If no tool or usable photo is available, use a text opening and disclose the missing film. If the user explicitly wants an illustration, a self-contained static SVG is supported. Never pass an illustration, generated scene or still-based zoom off as recorded footage. Do not leave the starter media in a user's deck.
4. Keep source files outside generated media/cover.* paths. Use the [talk builder](intake.md) for a new presentation. For an existing scaffolded deck, replace its media with the following command, using the actual paths.

```sh
python3 "<skill-directory>/scripts/build_cover.py" "my-talk" "scene.mp4"
```

The helper accepts local MP4, MOV, M4V, WebM, PNG, JPEG, WebP or SVG. It creates a poster, updates the marked HTML block and encodes a silent 1280×720, 30 fps H.264 film. It preserves the motion of video inputs, repeating short clips or taking the first eight seconds. Still images get a slow camera move. FFmpeg with libx264 is resolved from FFMPEG, PATH or the optional imageio-ffmpeg package. SVG encoding also needs resvg-py or a PNG export.

Video inputs require an encoder. If one is unavailable, use a still for browser motion and disclose the fallback. Use `--poster-only` explicitly for that mode if dependencies are unavailable or encoding fails. If an MP4 was explicitly requested, resolve the missing dependency where possible and report any remaining gap. For a completely static cover use `--poster-only` and add `data-static` to the first slide. Keep the local source artwork, prompt or SVG and media provenance in the project notes. State whether you delivered an MP4 or browser motion.

## Check the handoff

The full [opening sequence](runtime.md#presentation-timing) takes 9.024 seconds inside the first slide's allocation. It runs once on a fresh cover load. Click, Esc, Space or a navigation arrow skips to the cover without advancing. Direct links to other slides bypass it. The video starts muted on the cover and pauses on exit. Test quick skips, back navigation, manual pause, a missing MP4, reduced motion, print, mobile cropping and the static poster. Generated visuals illustrate the topic and must not be presented as measured evidence.
