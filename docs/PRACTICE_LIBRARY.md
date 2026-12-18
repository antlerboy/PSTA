# Public service practice

The public resource library lives at `/community/practice/`. Visitors can reach it from the home-page introduction, the ‘Knowledge base’ link beside ‘Tools’ in the main menu, or the Community page. `/resources/` continues to redirect to `/insights/`.

## Build and preview

Run `python scripts/build_site.py` from the repository. The workflow must run `python3 scripts/apply_practice_library.py deploy` after the existing visitor and learning publication passes and before the final audit. Run `python scripts/test_practice.py` for the public-boundary and deterministic-build tests. No extra Python packages are required.

Run `node --test scripts/test_practice_search.mjs` for the five practical-question retrieval checks and the no-result check. The 100 reviewed answers are in `content/practice/questions.json`; each has a jurisdiction, dated source links, and related questions. Question search supports a topic plus a live predicament, URL filters, and browser history. Its static answer links remain available if JavaScript or its data request fails.

For browser checks, install or use an existing Playwright runtime, set `PLAYWRIGHT_MODULE` to its module path and `BROWSER_EXECUTABLE` to an authorised isolated Chromium/Edge executable if needed, and run `node scripts/test_practice_browser.cjs`. `PRACTICE_ORIGIN` defaults to the loopback preview above; `PRACTICE_QA_OUTPUT` selects a separate evidence folder. The test launches a fresh headless profile, blocks external requests, and doesn't use signed-in sessions. It covers desktop/mobile layout, keyboard navigation, combined filters, deep links/history, saved sets and link exports, static reading, and failed catalogue requests.

Preview with `python -m http.server 8769 --bind 127.0.0.1 --directory deploy`, then visit `http://127.0.0.1:8769/community/practice/`. This is a local preview, not a deployment. Stop the server with Ctrl+C. Existing JavaScript tests can still be run with the repository's established Node commands.

## Which sources to include

Apply the public service decision and evidence test in [the publishing guide](NEWS_AND_SOCIAL_PUBLISHING.md#what-belongs-on-the-psta-site) to each source, including material found through another site, an archive import, or a reference list. Follow the argument or exercise far enough to establish what it contributes. Check the withdrawals register first. A website listing is evidence of what the listing says, not the contents of a recording.

For a new resource or changed source URL, add an entry keyed by resource ID in `editorial/practice-reviews.json` in the same change. Use the exact source URL. Give two distinct descriptions of at least five words each. Use only public information. Example format:

```json
{
  "example-repayments": {
    "url": "https://example.org/housing-repayments/",
    "service_decision": "Housing officers agreeing an affordable weekly payment with a tenant.",
    "source_evidence": "The worked example shows how paying off arrears can displace current rent."
  }
}
```

Keep this review outside the public search data. Recheck any substantive revision. When withdrawing a source, inspect related records, collections, answers, and the home page before building. Check the generated search file, static routes, and sitemap after deployment.

## Public content contract

`content/practice/resources.json` contains only approved public-link records. `scripts/practice_schema.py` rejects unknown fields, uncleared publication states, duplicate IDs and canonical URLs, unsafe URLs, and private filesystem paths. It validates before any catalogue data reaches HTML or the public search asset. All source-derived text is escaped in generated HTML; the browser search creates text nodes.

Each resource has an original editorial description, use, limits, author or contributor, source organisation, source date/version where established, catalogue addition and verification dates, practical questions, topics, audience, and setting. The resource type separates offers, arguments, cases, research, tools, and assessments. Related reading by topic doesn't claim lineage. Explicit relationships carry their own source evidence.

Source access and reuse permissions are different. This edition links to originals; it doesn't rehost their text, diagrams, files, or recordings. The internal rights/inspection ledger must never be copied into this repository, `deploy`, search data, feeds, or previews. Only the strict public dataset is a build input.

## Bounded ingestion

`scripts/import_practice.py` accepts an explicit JSON URL list and a private destination outside this source repository. It allows only the named public source hosts, refuses private/authenticated route families and unsafe redirects, observes robots instructions, limits pages and response bytes, spaces requests, and stops a batch on server retry responses. It parses inert HTML and never executes source scripts. It doesn't follow links automatically or approve a record.

Use `python scripts/import_practice.py sources.json /private/review/destination --max 180`. Replace those paths with the authorised local source list and separate review folder. `--refresh` checks content hashes and flags changes. An unchanged checkpoint skips completed requests and doesn't change files. Review withdrawn, changed, or superseded sources before editing the public dataset. Keep dated rights and source evidence in the separate review folder, not in Git.

## Search and reading sets

The static page contains every resource link without JavaScript. Readers can combine text, topic, audience, resource type, practical question, and author. Audience options come from the records’ intended-reader tags, with capitalisation differences treated as the same role. Each resource links its intended readers back to that selection. The URL records the filters, browser history restores them, and Reset clears them. Reading sets store only resource IDs in browser local storage; download creates a text file with public links. Shared set URLs contain public resource IDs and add them to the recipient's existing set. No server, AI service, account, or assessment answers are involved.

Library assets use `/assets/practice-library/`. The older `/assets/practice/` clinic downloads belong to the existing site and must remain untouched. A failed catalogue fetch leaves every static resource link readable and disables saved-set actions rather than implying success.

## Community handoff

The verified `/contribute/` page is the real editorial destination; links don't pretend to submit a form. Resource pages offer corrections and public experience. Case clinics remain the route for a facilitated conversation about a live problem. The new contribution guidance is an editorial proposal and remains subject to the PSTA's existing rules.

`discussion-adapter.js` is a disabled, reviewable adapter for a possible Discourse service. Enabling it requires the PSTA owner to appoint moderators, approve identity and privacy arrangements, and supply verified existing resource-topic IDs and an HTTPS forum origin. It creates links only; no account, topic, invitation, notification, or service has been created. No forum has been identified or approved in this commission.

## Integration and rollback

The source baseline is the exact public archive of upstream `7a32c6e5c56adb280eba7976ff7666cb053a80c4`. The isolated archive has its own local Git baseline commit; it doesn't pretend to be an upstream descendant. The supplied integration patch applies to those upstream file contents.

Commission 16 owns integration/release, commission 04 owns marketing pages, and commission 05 retains learner-continuity priority. Apply the patch in their current authorised checkout after checking changes since the recorded upstream baseline; run the full build, audits, browser tests, and signed-out canonical checks before release. No deployment is authorised by this document.

Rollback is to revert the library integration commit (new practice files plus one workflow pass). Rebuild from the prior known-good release through the same owner. No database or account migration is involved; browser reading sets can remain harmlessly in local storage. Don't revert unrelated learner or marketing work.

The existing audit's `wp-content` check is relaxed only for validated external original-source anchor links inside the library. Embedded legacy assets, unapproved sources, and all older pages retain the original restriction. `practice_audit.py` and its negative tests enforce that distinction.

Source checks distinguish an inspected publisher description, selected report sections, a draft or abstract, and a full text. No claim that every linked report or recording was read/watched follows from catalogue inclusion. Automated link checks can be refused even where a signed-out public body was retrieved through a different route; retain the dated verification limitation and review genuine failures. The private coverage receipt records unresolved archive and newsletter leads. It must not become a public build input.

## Pull-request checks

The existing read-only quality workflow runs the public-boundary and deterministic-build tests, practical-question retrieval, existing Compass tests, and latest-selection/expiry tests before reconstructing and auditing the complete site. The publish workflow still runs only on main or an explicitly requested dispatch; opening this review branch does not publish it. The review commit is a child of the verified upstream main, rather than the isolated archive history.

## Reviewed answer and help changes

The current integration preserves the published learning pages from main `551a7f9d67d2243f9328a99861899a8fcfd37475`. It revises 17 question records, including one citation-only correction, and adds contextual case-clinic or team-learning handoffs to 12 non-urgent questions. The corpus remains 1,165 resources and 100 answers. The answer citations now comprise 234 references to 135 distinct public URLs; the initial external URL-check totals describe the earlier batch. Later reading scopes are retained in the citations.

The source and editorial checks are agent reviews. Practitioner feedback and human editorial acceptance must be recorded separately; they must not be inferred from a passing build. The separate review packet contains unanswered real-work scenarios, not fabricated review responses.

The Pages workflow performs bounded signed-out verification after deployment, including dataset byte hashes, all index cards, six practical answers, eight collections, and five static assets. The verification report is a workflow artifact; deployment and verification are distinct states.

## Prevention and early intervention

The library indexes the guide at `/prevention/`, its key chapters, and selected public sources using `content/practice/resources-prevention.json`. The complete web edition and PDF use `content/prevention/chapters.json`. In each chapter maintain the stable slug, decision question, scope of evidence, source links, and their limits. Update the related existing practice questions and collections when the advice they point to changes. Use the existing web-estate editorial review and corrections route.

The website build renders the guide through the existing practice page shell. To refresh the tagged PDF and editable workbook with Python, python-docx, and LibreOffice available:

```sh
python scripts/build_prevention_downloads.py --guide content/prevention/chapters.json --workbook --out overrides/assets/prevention
```

For a new dated edition update the filenames, dates, page metadata, and download labels together. Retain dated downloads when replacing them so that circulated links continue to work. Keep source material in its original location and link to third-party work with attribution.
