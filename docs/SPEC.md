# Local digest spec

Dec 16, 2026 · @Andrew

A weekly email of local goings-on, tailored to your interests, with a web UI to manage your preferences.

## Motivation

- Build something that is real social good, with LLMs at the center, to show they can do good.
- Distill what busy people need to know, as MyReps did.
- Get people engaged and out of their houses.
- Explore recommendations that are good for you.

## What it covers

Things that are currently relevant nearby, such as new restaurants opening and local ordinances. It is not an event calendar of things happening on specific days.

## Product

- A simple web UI to manage preferences, address, email and so on.
- An email once a week with local updates.
- A button in the web UI that triggers the digest on demand, over a fixed window of the last week. It lets you test how preference changes affect the result.

## How it works

- **No collaborative filtering.**
- **Search:** an LLM with web search builds a picture of what’s happening.
  - Some searches are shared by all users in an area.
  - Some are specific to each user’s preferences. To save tokens, store a list of saved searches and websites to scrape for each user.
- **Shortlisting:** narrow each user’s results to what goes in the email. Likely a hybrid of a lightweight LLM and a classifier, such as a text classifier, cross-encoder or Jev-type model. This needs tuning.
- **Learning:** the pipeline should have some way to optimize over time.

## To figure out

- The shortlisting mix and how to tune it.
- How the pipeline learns.
- How locally to scope searches
