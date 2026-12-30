---
name: imagetrans-translation
description: Translate Chinese text in graphics into English PNGs with local ImageTrans. Use for attached images or image directories, animated GIFs with fixed or moving text, rendered translation requests, and corrections to previous ImageTrans output. Excludes prose-only document translation.
---

# ImageTrans Translation

Codex owns translation and visual QA. ImageTrans owns text detection, OCR support, text removal, typesetting, and rendering. Produce English PNGs without using ImageTrans machine translation or generative image editing. Match the requested fidelity; default to a readable localization, while preserving complete or polished localization when requested.

## Run

1. Resolve every attached image or image-directory input before writing anything. Treat all images in one request as an image set; the set is resolved when every intended file has a stable absolute path.
2. Run `python3 scripts/imagetrans.py preflight`. Continue when it reports a compatible local ImageTrans installation.
3. Prepare one isolated run with `python3 scripts/imagetrans.py prepare --input <path>` for each input. Continue when the command reports the project path and staged source.
4. Run `python3 scripts/imagetrans.py ocr --run-dir <run-dir>`, then `extract --run-dir <run-dir> --output <translations.json>`. Audit for recall against the source image: split harmful merges, add missed meaning-bearing text, delete false positives, and repair OCR or geometry before translating.
5. Build one term map for the image set. Reuse verified terminology already present in the invoking skill or conversation, then exact source-plus-context matches from `python3 scripts/imagetrans.py correction-list`. For any remaining unresolved, unstable, or ambiguous term, follow [conditional research](references/research.md).
6. Translate authored graphic content into concise natural English at the requested fidelity. Preserve branding, watermarks, usernames, existing English, and non-informational decoration. Keep terminology consistent across the image set.
7. Run `python3 scripts/imagetrans.py apply --run-dir <run-dir> --translations <translations.json>`, then `python3 scripts/imagetrans.py render --run-dir <run-dir>`, and inspect its snapshot against the source at full resolution. Default to one render. Repair and rerender only for wrong meaning, unreadable meaning-bearing text, harmful overlap, or damage outside edited regions; retain the existing allowance of at most two repair renders. Accept minor styling variance, tidy overflow, and nonessential residual Chinese in a readable localization.
8. Publish the best inspected snapshot with `python3 scripts/imagetrans.py finish --run-dir <run-dir> --render-index <n> --qa-pass` when it meets the requested fidelity. Use `--needs-review` when a material defect remains and report it precisely. A successful run leaves only collision-safe PNGs in `~/Downloads/`.

## Animated GIF

`imagetrans.py` accepts still images only, so translate a GIF's distinct text states as an image set and composite them back with Pillow. The steps below are written for text that stays at a fixed position while other content moves. Text that moves or sits on a changing background is translated too, with the differences under Moving text. In a gameplay clip, translate the text that was added to the footage, such as subtitles and notes, and leave the text of the game itself, such as button names, unless the request asks for it.

1. Read the source with Pillow: dimensions, frame count, every frame's duration, and the loop value. Take each frame as `seek(i)` then `convert("RGB")` so partial frames arrive fully composited.
2. Find the text states: crop each text region on every frame, hash the crop, and record the first frame of each distinct state. A slideshow GIF, where every frame is its own still, has one state per frame.
3. Export one PNG per text state into a temporary work directory and run the workflow above on that directory as one image set, with `prepare --downloads-dir <work-dir>` so state PNGs stay out of `~/Downloads/`. Reuse identical geometry, font size, and colors for a box in every state it appears in, so text stays still between states.
4. Compose the frames before `finish`, which deletes the run directory and its renders. Start each output frame from its source frame, paste only the translated box rectangles from the render of the state active on that frame, and restore from the source frame any non-text mark a box covers. Continue when the regions that carry motion are pixel-identical to the source on every frame. Slideshow frames are the renders themselves.
5. Quantize every frame with one shared palette and no dithering, since per-frame palettes flicker, then save full frames with the source's per-frame durations and loop value.
6. Verify the GIF: frame count, dimensions, every duration, and loop equal the source; every decoded frame equals its quantized composite; `ffmpeg -v error -i <gif> -f null -` prints nothing. Inspect every text state and every transition at full resolution.
7. Copy the GIF to `~/Downloads/` under a collision-safe `_en.gif` name, confirm its SHA-256 matches the verified file, then close the run with `finish --qa-pass`. Report the GIF path in place of PNG paths.

### Moving text

- In step 2, inspect every frame and record where each label is on it, including frames where the edge cuts it off and frames without it.
- In step 3, export one frame per distinct label in which it is fully visible, so that each label is rendered once.
- In step 4, paste the rendered label at the recorded position on each frame, with the same size and style throughout, and cover all that is visible of the source label. Frames without the label, and everything outside the pasted labels, stay as in the source.
- In step 6, also compare source and result side by side on every frame with a label and on the frames around each appearance, change, and disappearance. No source text that was to be translated remains, no label stands where the source has none, and labels do not jump.
- Finish with `--needs-review` and the reason when a label cannot be followed or covered cleanly, for example because it scales or rotates.

## Corrections

For an explicit correction or forget request, follow [correction handling](references/corrections.md).

## Completion gate

Finish only after every meaning-bearing area required by the requested fidelity is accounted for, every rendered PNG has been visually checked, no material ambiguity, unreadable critical text, harmful overlap, or unintended damage remains, and the Downloads outputs match the promised names. Report each PNG path, any material limitation, and any correction recorded.
