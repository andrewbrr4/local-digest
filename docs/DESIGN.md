# Design

See [SPEC.md](./SPEC.md) for the original product spec and [COMPETITORS.md](./COMPETITORS.md).

## Pipeline

```
           ┌─────────────── shared per (area_key, window) ───────────────┐
user ──▶ area search ×3 themes (civic / openings / community) ──┐
     └─▶ plan searches (once per prefs_version) ─▶ personal search ─┤
                                                                     ▼
                                               candidates (dedup, minus already-emailed)
                                                                     ▼
                                     shortlist: LLM score 0-10 + feedback category prior
                                                                     ▼
                                          compose (subject, intro, blurbs) ─▶ render ─▶ email
```

Code: `backend/app/pipeline/` — `search.py`, `research.py`, `shortlist.py`, `compose.py`, `run.py`.

### Search
- **One research call = Claude + server-side web search + structured output**, in a single request
  (`research.py`). No Tavily, no LangChain: the Anthropic `web_search_20260318` tool (with dynamic
  filtering) does the searching and Claude returns `Findings` directly.
- **URL grounding:** after the call, items whose URL wasn't in any search result are dropped.
  Models sometimes produce plausible URLs from memory; a digest with dead links loses trust.
- **Area searches** run as three themed passes so one noisy story can't eat the whole search
  budget. They're keyed by `area_key` (`state:city:name` or `state:county:name`) and window end,
  and cached in `area_search_runs`, so the second user in a city that week pays nothing.
- **Personal searches** are planned by the LLM from topics + free text + "leave out", and stored in
  `saved_searches` tagged with `prefs_version`. Changing search-relevant preferences bumps the
  version, so searches are re-planned lazily on the next run. Queries and sites (`allowed_domains`)
  run as two parallel research calls. Results are also cached per window + prefs_version, so
  repeated "preview" clicks are cheap.
- **Window:** fixed, the last 7 days ending today (UTC). Preview runs and scheduled runs use the
  same window, so a preview shows what the email would have been.

### Shortlisting
Hybrid, as the spec suggests, with a seam for a trained model later:
1. **LLM relevance score** (Haiku-class model, low effort, batches of 40) from the user's
   preferences plus their recent likes/dislikes as in-context examples.
2. **Category prior** from feedback (`category_priors`): Laplace-smoothed share of positive
   feedback per category, mapped to ±1.5 points. Clicks count as half a thumbs-up.
3. Final = (1) + (2); keep up to 8 items scoring ≥ 5.

Every candidate and score is stored in `digest_items` (included or not). Joined with `feedback`,
that is the training set for a cross-encoder / classifier, which can replace or blend with (1).

### Learning (v1)
- Email links are signed tokens: "Read the story" records a click, "More/Less like this" record
  up/down, then redirect.
- The web UI's "Why these" panel takes the same feedback.
- Feedback flows into the next run via in-context examples and category priors. No per-user
  training yet.

### Compose
One call writes subject, intro, and one blurb per item as **parallel flat lists** (lesson from
MyReps: nested list-of-object schemas occasionally came back stringified). Blurbs are padded
from summaries if the model returns too few.

## Observability
Langfuse v5 is OpenTelemetry-native, and the Anthropic SDK (2.x) emits `gen_ai.*` OTel spans. So
every Claude call is captured automatically (model, tokens, cost, prompt/output), nested under
`@observe` stage spans. One trace per digest: `digest-run`, with `session_id` = digest id and
`user_id` = user id. `digests.trace_id` links a run to its trace.

Trace names: `digest-run` › `area-search`, `personal-search` › `plan-searches`, `shortlist`,
`compose`.

## Auth
Passwordless: email → signed magic link (30 min) → signed session cookie (30 days). In dev, the
sign-in response includes the link so you don't need an inbox.

## Open questions (from the spec, with current answers)
- **How locally to scope searches?** Per-user `scope` (neighborhood / city / county). Neighborhood
  shares the city's area search but adds a ZIP hint; a dedicated neighborhood pass is an obvious
  next step once we see whether city-level results feel too broad.
- **Quiet weeks:** currently a short "quiet week" email. MorningMail widens the radius instead;
  worth trying (city → county) before falling back to the quiet email.
- **Shortlisting mix:** see above. Next: an offline eval set from `digest_items` + feedback, then
  try a cross-encoder against the LLM scorer.
- **Deduping the same story across outlets:** URL dedup only today. Title-similarity dedup is a
  likely next fix.
- **Non-US addresses:** the Census geocoder is US-only.
