---
name: imagetrans-efootball
description: Translate Chinese Amadeusz/eFootball graphics into English PNGs with local ImageTrans. Use for attached images or image directories, for requests to render an English eFootball graphic, and for corrections to a prior ImageTrans translation. Excludes article prose and general-purpose image translation.
---

# ImageTrans eFootball

Codex owns translation and visual QA. ImageTrans owns text detection, OCR support, text removal, typesetting, and rendering. Produce English PNGs without using ImageTrans machine translation or generative image editing.

## Run

1. Resolve every attached image or image-directory input before writing anything. Treat all images in one request as an image set; the set is resolved when every intended file has a stable absolute path.
2. Run `scripts/imagetrans.py preflight`. Continue when it reports a compatible local ImageTrans installation.
3. Prepare one isolated run with `scripts/imagetrans.py prepare --input <path>` for each input. Continue when the command reports the project path and staged source.
4. Run `scripts/imagetrans.py ocr --run-dir <run-dir>`, then `extract --run-dir <run-dir> --output <translations.json>`. Compare every box with the source image and edit that JSON to repair missed text, OCR errors, or geometry before translating.
5. Build one term map for the image set. Reuse verified terminology already present in the invoking skill or conversation, then exact source-plus-context matches from `scripts/imagetrans.py correction-list`. For any remaining unresolved, unstable, or ambiguous eFootball term, follow [conditional research](references/research.md).
6. Translate authored graphic content into concise natural English. Preserve branding, watermarks, usernames, existing English, and non-informational decoration. Keep terminology consistent across the image set.
7. Run `apply --run-dir <run-dir> --translations <translations.json>`, then `render --run-dir <run-dir>`, and inspect its snapshot against the source at full resolution. Verify that intended Chinese is gone, English is correct and consistent, text is readable without harmful overlap, and content outside edited regions is intact. Repair only affected targets, geometry, font sizes, or RGB colors in the extracted JSON; rerun `apply` and `render` at most twice. Prefer concise wording and wrapping; modest overflow is acceptable when tidy and unobstructive.
8. Publish the best inspected snapshot with `finish --run-dir <run-dir> --render-index <n> --qa-pass`. If a defect remains after the two repairs, use `--needs-review` instead and report it precisely. A successful run leaves only collision-safe PNGs in `/Users/albert/Downloads/`.

## Corrections

For an explicit correction or forget request, follow [correction handling](references/corrections.md).

## Completion gate

Finish only after every intended text area is accounted for, every rendered PNG has been visually checked, no meaning-changing ambiguity remains, and the Downloads outputs match the promised names. Report each PNG path and any correction recorded.
