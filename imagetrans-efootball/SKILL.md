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
4. Run ImageTrans OCR through the command reported by the helper, then use `scripts/imagetrans.py extract` to obtain every source box. Compare all boxes with the source image; repair missed text, OCR errors, or geometry before translating.
5. Build one term map for the image set. Reuse verified terminology already present in the invoking skill or conversation, then matching user corrections. Browse only for remaining eFootball terms that are unresolved, unstable, or ambiguous. A required research outage stops the run after two alternate retries; a meaning-changing ambiguity stops before rendering and is asked of the user.
6. Translate authored graphic content into concise natural English. Preserve branding, watermarks, usernames, existing English, and non-informational decoration. Keep terminology consistent across the image set.
7. Inject the reviewed targets, render with ImageTrans, and inspect the PNG. Prefer concise wording, wrapping, and readable resizing; modest overflow is acceptable when tidy and unobstructive. Perform at most two targeted repair passes.
8. Deliver with `scripts/imagetrans.py finish`. A passing run leaves only a collision-safe `<source-stem>_en.png` in `/Users/albert/Downloads/`. An unresolved visual defect leaves only `<source-stem>_en_needs-review.png` plus a precise warning.

## Corrections

An explicit user correction both regenerates the current image when its source remains available and updates the contextual correction store. A later correction replaces the same contextual record; an explicit forget request deletes it. If correction persistence fails, report the partial failure instead of claiming success.

## Completion gate

Finish only after every intended text area is accounted for, every rendered PNG has been visually checked, no meaning-changing ambiguity remains, and the Downloads outputs match the promised names. Report each PNG path and any correction recorded.
