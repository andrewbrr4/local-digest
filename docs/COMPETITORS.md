# Competitors

## MorningMail — https://morningmail.ai/en/blog/ai-newsletter-ideas

AI newsletter builder. Each newsletter is "just a prompt an AI agent answers each day": you write
a plain-language brief (topic, tone, constraints like "skip national politics" or "cite the local
outlet"), and an agent searches the live web and emails a daily edition. One template can hold
several sections, each with its own prompt. On quiet days it widens to the surrounding area rather
than sending an empty email. Their showcase leads with local use cases: a village digest that
widens to the valley, local news in English for expats, a single sports club, a train line's
disruptions. First edition free; pricing on their site.

**Where we overlap:** free-text preferences answered by an LLM with web search; local news is a
headline use case for them.

**Where we differ (on purpose):**
- **Local-first, not general-purpose.** Area-wide searches are shared across everyone nearby,
  which makes them cheaper per user and lets us invest in better local sourcing (city/county
  sites, local outlets) rather than whatever a single prompt finds.
- **Weekly and curated, not daily.** The point is to distill for busy people, then get them out
  of the house. A quiet week gets a short "quiet week" email instead of padding.
- **Structured preferences + free text.** Topics and scope (neighborhood/city/county) give the
  pipeline handles that a single prompt doesn't; free text still captures the long tail.
- **Learns from feedback.** "More / less like this" in every email feeds shortlisting. MorningMail
  tunes by editing the prompt.
- **Transparent.** The web UI shows every candidate we found and how it scored, so you can see why
  something was left out and tune for it.
- **Civic floor.** Things that affect everyone nearby (a new ordinance, a closure) get a minimum
  score regardless of topic picks: part of the mission is keeping people informed.

Their "widen the radius when quiet" behaviour is worth borrowing (see DESIGN.md open questions).
