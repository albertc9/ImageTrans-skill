# Conditional term research

Open this branch only when verified context and matching corrections leave a term unresolved, unstable, or ambiguous. Do not browse again merely to confirm a term already established in the invoking skill or current conversation.

1. Search for the term in its visible image context. Prefer current official product or publisher material, then reliable domain sources when official wording is absent.
2. Record the chosen English in the request-level term map and reuse it across the whole image set. Keep URLs in working notes; routine evidence does not belong in the final response.
3. If the research tool fails, retry at most twice using a materially different query or direct access to an official source.
4. If access still fails, run `python3 scripts/imagetrans.py cleanup --run-dir <run-dir>` for every prepared run, produce no PNG, and report the unresolved terms plus the failed routes. Never silently substitute model memory.
5. If research works but leaves alternatives that change the image's meaning, ask the user before target injection. Resolve stylistic alternatives autonomously.
