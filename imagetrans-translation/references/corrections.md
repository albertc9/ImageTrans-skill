# Explicit correction handling

Open this branch only when the user explicitly corrects a rendered translation or asks to forget a prior correction. Never infer a correction from model preference.

- Set or replace: run `python3 scripts/imagetrans.py correction-set --source <Chinese> --context <concise visual context> --target <English>`. If the source image is still accessible, rerun the normal workflow with this exact correction and deliver the newly rendered PNG.
- Forget: run `python3 scripts/imagetrans.py correction-forget --source <Chinese> --context <same context>`. Do not regenerate unless the user also requests a new translation.
- Match only the same normalized source and context. A correction is not a global glossary entry.
- If persistence fails, leave malformed data untouched, continue the requested rerender when possible, and report exactly which part failed. Do not claim the correction will be reused.
