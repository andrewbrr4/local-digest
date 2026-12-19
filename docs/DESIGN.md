# How Local Digest works

This document explains how the weekly digest gets built, and why it is built that way. For what
the product is meant to do, read [SPEC.md](./SPEC.md). For similar products, read
[COMPETITORS.md](./COMPETITORS.md).

Links to code point at specific line numbers (GitHub style, `#L41-L60`). If the code has moved
since this was written, search the file for the name given next to the link.

## The big picture

Each digest is produced by a pipeline of steps. The code lives in `backend/app/pipeline/`, and
[`run.py`](../backend/app/pipeline/run.py#L91-L153) (`_run`) runs them in order.

1. **Search** ([`search.py`](../backend/app/pipeline/search.py)): find this week's local news for
   the user. There are two kinds of search:
   - **Area searches** look for general news about the user's city or county. Every user in the
     same place shares these results.
   - **Personal searches** look for news that matches this one user's interests.

   Both kinds run at the same time. Every story they find is saved as a row in the `items` table.
2. **Gather the candidates** ([`shortlist.py`](../backend/app/pipeline/shortlist.py#L51-L77),
   `candidates`): load this week's stories for the user's area from the database, remove duplicate
   links, and remove anything the user was already emailed.
3. **Shortlist** ([`shortlist.py`](../backend/app/pipeline/shortlist.py#L137-L196),
   `shortlist`): score every candidate for how relevant it is to this user, and keep the best ones.
4. **Write** ([`compose.py`](../backend/app/pipeline/compose.py)): write the subject line, an
   introduction and a short summary of each chosen story.
5. **Render and send** ([`email/render.py`](../backend/app/email/render.py),
   [`email/send.py`](../backend/app/email/send.py)): fill in the HTML email template and send it.

```
User's preferences
   │
   ├──▶ Area searches (3 calls: civic, openings, community) ──┐  shared by everyone in the area
   │                                                           │
   └──▶ Plan personal searches (1 call, reused for weeks) ─▶   │
        Personal searches (up to 2 calls: queries, sites) ─────┤  specific to this user
                                                               ▼
                          `items` table in the database (every story found)
                                                               ▼
                 Candidates for this user (duplicates and already-sent stories removed)
                                                               ▼
               Shortlist: 1 scoring call per 40 stories, adjusted by the user's past feedback
                                                               ▼
               Write: 1 call for subject, intro and summaries ──▶ HTML template ──▶ send
```

## Every call to Claude, at a glance

A full digest makes between 3 and 9 calls to Claude, depending on what is already saved. Each one
returns structured data, not free text; each step below describes the shape its call returns.

| # | Step | Model (setting) | Prompt | Web search? | Returns | Runs when |
|---|---|---|---|---|---|---|
| 1 | Area search, ×3 | Opus 5.5 (`RESEARCH_MODEL`), effort from `RESEARCH_EFFORT` (medium) | system: [`RESEARCH_SYSTEM`](../backend/app/pipeline/research.py#L41-L60); user: [area task](../backend/app/pipeline/search.py#L114) with [`AREA_THEMES`](../backend/app/pipeline/search.py#L29-L46) | Yes, up to 8 searches per call | `Findings` | First user in the area that week |
| 2 | Plan personal searches | Opus 5.5 (`RESEARCH_MODEL`), effort low | [`PLAN_PROMPT`](../backend/app/pipeline/search.py#L132-L146) (no system prompt) | No | `SearchPlan` | After the user changes a search-related preference, or the first time |
| 3 | Personal search: queries | Opus 5.5, effort medium | system: [`RESEARCH_SYSTEM`](../backend/app/pipeline/research.py#L41-L60); user: [queries task](../backend/app/pipeline/search.py#L224-L228) | Yes, up to 8 searches | `Findings` | Once per user per week (per preferences version) |
| 4 | Personal search: sites | Opus 5.5, effort medium | system: [`RESEARCH_SYSTEM`](../backend/app/pipeline/research.py#L41-L60); user: [sites task](../backend/app/pipeline/search.py#L243-L249) | Yes, limited to the planned sites, 2 searches per site | `Findings` | Same as 3 |
| 5 | Score candidates, 1 call per 40 | Haiku 5.5 (`SHORTLIST_MODEL`), effort low | [`SCORE_PROMPT`](../backend/app/pipeline/shortlist.py#L117-L134) | No | `Scores` | Every digest |
| 6 | Write the email | Opus 5.5 (`RESEARCH_MODEL`), effort low | [`COMPOSE_PROMPT`](../backend/app/pipeline/compose.py#L13-L28) | No | `Composed` | Every digest with at least one story |

Model names and defaults are in [`config.py`](../backend/app/config.py#L38-L42).

## Step 1: Searching

### How one research call works

Calls 1, 3 and 4 all go through a single function,
[`research()` in `research.py`](../backend/app/pipeline/research.py#L62-L115). It is given:

- a **task**: a short user message saying what to look for (each kind of search writes its own);
- the **date window** (the last 7 days);
- optionally, a **list of allowed websites**, and a **search limit**.

What happens inside:

1. **One request to Claude, with web search turned on.** The request carries the shared system
   prompt [`RESEARCH_SYSTEM`](../backend/app/pipeline/research.py#L41-L60), the task as the user
   message, and Anthropic's built-in web search tool (`web_search_20260318`). The system prompt
   tells Claude what counts as news (new and relevant to residents, not an events calendar), to
   keep to the date window and the area, to prefer local sources, to copy links exactly from
   search results, and that returning nothing in a quiet week is fine.
2. **Claude does the searching itself.** Anthropic's servers run the searches Claude asks for,
   and feed the results back to Claude, all inside the same request. Our code doesn't see the
   searches happen one by one. It gets back one response containing the search results and
   Claude's final answer.
3. **The answer comes back in a fixed shape.** The request uses structured outputs
   (`client.messages.parse(output_format=Findings)`), so Claude's final answer must match the
   [`Findings`](../backend/app/pipeline/schemas.py#L28-L39) schema: a list of stories, each with
   - `title`: a short headline;
   - `summary`: 2-3 factual sentences (what, where, when);
   - `why_it_matters`: one sentence on why a resident would care;
   - `url`: the source page, copied from a search result;
   - `source`: the publication or site name;
   - `category`: one of the 12 topic keys from [`topics.py`](../backend/app/topics.py), or
     `other`. Claude sees only the bare keys, not the topic labels or descriptions;
   - `published`: the publication date, if known.

   The field descriptions in the schema act as part of the prompt: they're how Claude learns, for
   example, that a summary should be 2-3 sentences.
4. **Long searches can pause and resume.** If Claude needs more time, the API stops with a
   `pause_turn` signal. The code sends the partial response back so Claude can carry on, up to 4
   times.
5. **Every link is checked.** The code collects every link that appeared in the actual search
   results. Any story whose link isn't among them is thrown away, because language models
   sometimes write a link that looks right but doesn't exist. Before comparing, links are
   simplified (lowercase domain, no `www.`, no trailing slash, query string ignored).
6. **Failures return an empty list.** If Claude refuses or the answer can't be read, the search
   returns no stories rather than stopping the whole digest.

**Why one call instead of a search service plus a separate model:** it is simpler. There is no
third-party search API (such as Tavily) and no framework (such as LangChain) to wire them
together.

### Area searches (call 1)

Code: [`ensure_area_items`](../backend/app/pipeline/search.py#L99-L129).

An area search looks for general local news, without any one user's interests applied. It runs as
three separate research calls at the same time, one per theme in
[`AREA_THEMES`](../backend/app/pipeline/search.py#L29-L46):

- **civic**: council decisions, ordinances, budgets, zoning approvals, transit changes, school
  board decisions, public comment periods
- **openings**: restaurants, shops, venues, parks and other places opening, closing or changing
- **community**: health or environmental advisories, new programs, volunteer calls, local business
  or arts news

The user message for each is one sentence ([line 114](../backend/app/pipeline/search.py#L114)):

> Find what's new in *{place}* this week. Focus on *{theme description}*.

*{place}* comes from [`describe_area`](../backend/app/pipeline/search.py#L49-L59): the city and
state, or the county and state for county-scope users. These results are shared with everyone in
the area, so it deliberately leaves out the user's neighbourhood and ZIP code, and for a city it
leaves out the county too (New York City spans five counties). (Personal
searches use [`describe_user_location`](../backend/app/pipeline/search.py#L62-L70) instead, which
does include them.)

**Why three calls instead of one:** if one big story dominates the week, a single search could
spend all its effort on that story. Splitting by theme makes sure each kind of news gets looked
at.

**Area results are shared.** Each place has an identifier called the *area key*: the state,
whether it's a city or county, and the name, all lowercase (for example `ca:city:oakland`). When
the three searches finish, their stories are saved in `items` with no user attached, and a row is
added to `area_search_runs` saying "this area has been searched for this week". The next user in
Oakland that week finds that row and skips the area search entirely.

### Planning personal searches (call 2)

Code: [`ensure_saved_searches`](../backend/app/pipeline/search.py#L149-L189).

Before personal searches can run, Claude writes a plan for them. The prompt,
[`PLAN_PROMPT`](../backend/app/pipeline/search.py#L132-L146), gives Claude the user's place, the
topics they ticked, what they wrote about their interests, and what they want left out. It asks
for 3 to 6 searches that cover this person's niche interests and don't repeat the area searches.
Claude replies with a [`SearchPlan`](../backend/app/pipeline/schemas.py#L42-L51): a list of
searches, each with a `kind`, a `value` and a one-line `rationale`. The kind is one of two:

- a **query**: a web search query, including the place name, for example
  `"Oakland Temescal bike lane"`;
- a **site**: the domain of a local website worth checking weekly, for example a neighbourhood
  association's site. Claude picks these from its own knowledge (this call has no web search),
  and is told to suggest only domains it's confident exist.

The plan is saved in the `saved_searches` table (at most 6 rows, rationale included), labelled with the user's
current `prefs_version`. Each user has this number, short for "preferences version". It goes up by
one whenever they change a preference that affects searching. A saved plan is only used while its
version matches, so changing preferences causes a new plan on the next run. Otherwise the same
plan is reused week after week.

### Running personal searches (calls 3 and 4)

Code: [`run_personal_searches`](../backend/app/pipeline/search.py#L192-L260).

The saved plan is split into its queries and its sites, and each group becomes one research call.
The two calls run at the same time.

**Queries (call 3).** All the planned queries go into one user message
([lines 224-228](../backend/app/pipeline/search.py#L224-L228)):

> Run these searches for a resident of *{place}* and report what's new this week. Their
> interests: *{what they wrote, or their topic keys if they wrote nothing}*.
> \- *query 1*
> \- *query 2*

Claude treats the list as suggestions: it decides which searches actually to run, up to 8.

**Sites (call 4).** The user message is one sentence
([line 244](../backend/app/pipeline/search.py#L244)):

> Check these sites for anything new this week relevant to *{place}*.

The site list itself isn't in the message. It's passed to the web search tool as `allowed_domains`,
which means every search Claude runs can only return pages from those sites. The search limit is
2 per site. Note that this message doesn't mention the user's interests.

Results from both calls are saved in `items` with the user attached, and labelled in the
`found_by` column with where they came from (for example `user:v3:queries`). If results with the
current preferences version already exist for this week, the searches are skipped. That makes
repeated "preview" clicks cheap.

### Which week a digest covers

A digest always covers the 7 days ending today (in UTC time)
([`current_window`](../backend/app/pipeline/run.py#L32-L35)). The research prompt is told that
"today" is the last day of that window. A preview from the web app and the scheduled weekly email
use exactly the same rule, so a preview shows what the real email would have contained.

## Step 2: Gathering the candidates

Code: [`candidates`](../backend/app/pipeline/shortlist.py#L51-L77).

This step makes no calls to Claude. It loads every story in `items` for the user's area key and
this week that is either an area story (no user) or one of this user's personal stories. It then
removes:

- **duplicate links**, keeping the first copy it sees (links are compared after lowercasing and
  removing a trailing slash);
- **stories already sent to this user**: anything that was included in an earlier digest that was
  actually emailed. Stories shown only in a preview aren't counted, so they can appear again.

## Step 3: Shortlisting (call 5)

Code: [`shortlist`](../backend/app/pipeline/shortlist.py#L137-L196).

There are usually more candidates than fit in one email. Each story gets a final score made of two
parts added together.

**Part 1: an AI relevance score from 0 to 10.** Candidates are sent to a small, fast model (Haiku)
in groups of 40. The prompt, [`SCORE_PROMPT`](../backend/app/pipeline/shortlist.py#L117-L134),
contains:

- the user's place, ticked topics, own description of their interests, and what to skip;
- up to 10 titles of stories they recently liked (a thumbs-up or a click) and up to 10 they
  recently disliked, as examples of their taste;
- a scoring guide: 9-10 "they'd be upset to miss it", 6-8 "clearly relevant", 3-5 "generally
  useful local news", 0-2 "irrelevant, outside their area, stale, or something they asked to
  skip". Civic news that affects everyone nearby should get at least a 5, even without a matching
  topic;
- the stories, one per line, each as a small JSON object with only `index`, `title`, `category`
  and `summary`. The scoring model doesn't see the link, the source, or "why it matters".

Claude replies with a [`Scores`](../backend/app/pipeline/schemas.py#L54-L61) object: a list of
entries, each with the story's `index`, a whole-number `score` from 0 to 10, and a `reason` under
15 words. The code matches scores back to stories by index. A story that comes back without a
score gets 0.

**Part 2: an adjustment from past feedback, between −1.5 and +1.5 points**
([`category_priors`](../backend/app/pipeline/shortlist.py#L80-L98)). For each category, the code
looks at the user's last 200 feedback actions on stories in that category. If they mostly liked
that category, its stories get a boost; if they mostly disliked it, a penalty. In the code this
is called the *category prior*.

- A click counts as half a thumbs-up.
- Every category starts from neutral, so one or two reactions only move the score a little, and it
  takes consistent feedback to reach the full ±1.5. (This is called Laplace smoothing: the
  calculation adds one imaginary like and one imaginary dislike before computing the share of
  likes.)

**Choosing the stories.** Stories are sorted by final score. The email includes up to 8 of them
(`DIGEST_MAX_ITEMS`), and only those scoring 5 or more (`SHORTLIST_MIN_SCORE`).

**Everything is recorded.** Every candidate, chosen or not, is saved in `digest_items` with its
final score, the model's reason, whether it was included, and its position in the email.
Together with the `feedback` table, this is a ready-made training set for a dedicated ranking
model later (such as a cross-encoder or a classifier).

## Step 4: Writing the email (call 6)

Code: [`compose`](../backend/app/pipeline/compose.py#L31-L70).

One call writes all the text. The prompt,
[`COMPOSE_PROMPT`](../backend/app/pipeline/compose.py#L13-L28), gives Claude the user's place and
interests, and the chosen stories in email order, each with its title, summary, "why it matters"
and source. Claude replies with a
[`Composed`](../backend/app/pipeline/schemas.py#L64-L69) object with three fields:

- `subject`: a **subject line** that names one or two concrete things (not "Your weekly
  digest");
- `intro`: a 2-3 sentence **introduction** that ends with a light nudge to go and see something
  or have a say, when there's something to nudge towards;
- `blurbs`: a list of strings, one **blurb** per story in the same order, 25-45 words each, news
  first and then why it matters, using only facts from the story.

The tone asked for is "a well-informed neighbor, not a marketer", with no emojis or exclamation
marks.

If Claude returns fewer blurbs than stories, or an empty one, the story's original summary from
the search step is used in its place.

**Why blurbs are a separate list.** The blurbs are matched to stories by position, rather than
returned as a list of story objects each containing a blurb. In the sister project MyReps, nested
response shapes occasionally came back broken, with part of the structure returned as a string of
text instead of real data, and flat lists avoided that. The project keeps every schema shallow for
the same reason: at most one level of objects inside a list, as in `Findings`, and never deeper.

**Quiet weeks.** If no story scored high enough, this step is skipped. The user gets a short email
with the subject "A quiet week in *{place}*", from the
[`empty.html`](../backend/app/email/templates/empty.html) template.

## Step 5: Rendering and sending

**Rendering** ([`render_digest`](../backend/app/email/render.py#L25-L47)). The email is HTML,
produced from the Jinja template
[`digest.html`](../backend/app/email/templates/digest.html) (which builds on
[`_layout.html`](../backend/app/email/templates/_layout.html)). It shows the place, "Week ending
*{date}*", the introduction, and for each story its source, title, blurb, and three links:
"Read the story", "More like this" and "Less like this". A "Change your preferences" link sits in
the footer. The category is passed to the template but not displayed.

**No link points directly at the news story.** Each of the three links goes to our own server,
`/api/t/{click|up|down}/{token}`. The token is signed, so it can't be forged, and records which
user, digest and story it belongs to. The handler,
[`routers/tracking.py`](../backend/app/routers/tracking.py), saves the feedback, then redirects:
"Read the story" to the news story's link, and the other two to a thank-you page in the web app.

**Sending** ([`send_email`](../backend/app/email/send.py#L16-L31)). In production the email is sent
through Resend, an email delivery service, with one API request per email. Without a Resend API
key (for example during local development), nothing is sent: the HTML is written to a file in
`backend/.outbox/` instead.

**What triggers a digest.**

- **The weekly email.** Google Cloud Scheduler calls
  [`/internal/cron/weekly`](../backend/app/routers/internal.py#L20-L45) once a day. It finds every
  active user whose chosen send day (`send_weekday`, Sunday by default) is today, and runs their
  digests, several at a time (`PIPELINE_CONCURRENCY`), with sending turned on.
- **"Run now" in the web app** ([`routers/digests.py`](../backend/app/routers/digests.py#L62-L75)).
  It runs in the background, and only sends an email if the user ticked the option to. Otherwise it
  is a preview, viewable in the web app. Only one digest per user can run at a time.

## How the digest learns from feedback

This is the first, simple version of learning.

- **Feedback comes from two places**: the tracked links in the email (described in Step 5), and
  the same buttons in the web app's "Why these" panel.
- **It affects the next digest in two ways**: recent likes and dislikes are shown to the scoring
  model as examples, and they shift the category adjustment described in Step 3.
- No model is trained per user yet.

## Monitoring (Langfuse)

Every run is recorded in Langfuse, a tool for inspecting what AI calls did, so you can see each
step of a digest, what Claude was asked, what it answered, how many tokens it used and what it
cost.

This works without much custom code. The Anthropic Python library reports every Claude call using
OpenTelemetry, a standard format for this kind of tracing data, and Langfuse understands that
format directly. Each pipeline step is wrapped with Langfuse's `@observe` decorator, so the Claude
calls show up grouped under the step that made them.

Each digest produces one trace (one recorded run) named `digest-run`. It is tagged with the digest
id and the user id, and the digest's database row stores the trace id (`digests.trace_id`), so you
can go from a digest straight to its trace. Inside it, the steps are named `area-search`,
`personal-search` (which contains `plan-searches`), `shortlist` and `compose`.

## Signing in

There are no passwords. The user enters their email address and receives a sign-in link that
works for 30 minutes. Clicking it signs them in for 30 days, using a signed cookie.

When running locally for development, the sign-in response also contains the link itself, so you
don't need a real inbox to sign in.

## Open questions

These come from the "To figure out" list in the spec, with where each one stands today.

- **How local should searches be?** Each user picks a scope: neighbourhood, city or county.
  Choosing "neighbourhood" currently reuses the city-wide area search and adds the user's ZIP code
  as a hint. If city-level results feel too broad, a dedicated neighbourhood search is the obvious
  next step.
- **What happens in a quiet week?** Today the user gets a short "quiet week" email. A competitor,
  MorningMail, widens the search area instead. That is worth trying (city, then county) before
  falling back to the quiet-week email.
- **How should shortlisting be tuned?** See Step 3. The next step is an offline test set built
  from `digest_items` and feedback, then trying a dedicated ranking model against the AI scorer.
- **The same story from several news outlets.** Today duplicates are only caught when the link is
  identical. Catching stories with very similar titles is the likely next fix.
- **Addresses outside the US.** Addresses are looked up with the US Census geocoder, which only
  covers the US.
