# News source files

Apply [the editorial test](../../docs/NEWS_AND_SOCIAL_PUBLISHING.md#what-belongs-on-the-psta-site) before adding an item. Identify a public service decision and the evidence in the source itself. Enter at least five words in each review field. The review is public in GitHub and stays out of the article, feed, and queues.

Each published news item is a Markdown file with a short front-matter block:

```text
---
title: "Public headline"
date: 2026-09-01
summary: "One or two public-facing sentences."
author: "The PSTA"
service_decision: "Housing officers agreeing a repayment plan with a tenant."
source_evidence: "The example shows when arrears repayments displace current rent."
social: "Suggested social copy."
channels: "RedQuadrant LinkedIn, The PSTA LinkedIn"
newsletter: yes
newsletter_targets: "PSTA, RedQuadrant"
draft: false
---

Full story in Markdown.
```

For a website correction that must not trigger the outbound distribution webhook,
set `distribute: no`. This leaves the item published and preserves its existing
social/newsletter queue selection. New website-only items should use empty
`channels` and `newsletter: no`.

The easier route is the repository's ‘Publish a PSTA news item’ issue form. Opening a completed form creates this file automatically, rebuilds the website and RSS feed, adds the item to the social and newsletter queues, and sends it to the optional distribution webhook.

`newsletter_targets` is optional. If `newsletter: yes` is set without it, the item is queued for both the PSTA and RedQuadrant newsletters.
