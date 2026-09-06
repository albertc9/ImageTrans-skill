---
name: imagetrans-translation
description: Translate Chinese text in graphics into English PNGs with local ImageTrans. Use for attached images or image directories, rendered translation requests, and corrections to previous ImageTrans output. Excludes prose-only document translation.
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

## Corrections

For an explicit correction or forget request, follow [correction handling](references/corrections.md).

## Completion gate

Finish only after every meaning-bearing area required by the requested fidelity is accounted for, every rendered PNG has been visually checked, no material ambiguity, unreadable critical text, harmful overlap, or unintended damage remains, and the Downloads outputs match the promised names. Report each PNG path, any material limitation, and any correction recorded.
