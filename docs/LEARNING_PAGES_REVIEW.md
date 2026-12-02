# Learning pages: publication and local review

The Public Service Transformation Academy has 100 approved learning enquiry pages, with publication approval recorded on 2 December 2026. Each connects a buying or learning question to existing or bespoke provision, practical exercises, and a workplace output. The scope, materials, teaching rights, faculty availability, delivery, time, support, and fee are agreed before booking. The pages do not establish 100 separately scheduled courses or new qualifications.

## Source and routes

`content/learning-pages/` is the authoritative directory of 100 JSON records. Each has a stable learning ID, distinct slug and question, audience, learning outcomes, application, delivery information, public source links, FAQs, and related learning. Publication records use `approved-for-publication` status and the recorded approval date. Changing a slug requires updating incoming `related_slugs` references and checking the effect on existing URLs.

The hub is `/learning-and-capability/explore/`; individual routes are `/learning-and-capability/{slug}/`. Both reuse the native learning-and-capability template and site assets. Public programme sources support subjects and published formats. The exercises and workplace outputs describe learning designs to agree for the particular programme; they do not transfer materials rights or guarantee faculty availability. Keep private teaching materials, learner records, and confidential workplace evidence outside the public repository.

## Native publication build

The standard native assembly runs `scripts/build_learning_publication.py deploy` before the site audit and publication validator. The publication pass requires exactly 100 approved records, renders their pages and hub, links the hub from the parent, and adds the 101 new routes to the sitemap. It writes the public catalogue to `assets/data/learning-pages.json`.

The pass changes indexing for those new routes. Existing non-indexable pages, including the current baseline of 50, retain their markup; the pass checks that they and the native robots file are unchanged. It does not apply a site-wide change to indexing.

Run from the repository root:

```sh
python3 scripts/build_site.py
python3 scripts/validate_learning_pages.py --site deploy --records content/learning-pages --report learning-publication-static.json --publication
python3 -m unittest discover -s tests -p test_learning_publication.py
```

Publication validation checks the learning content and structure, indexing, canonicals, sitemap inclusion, absence of internal review notices, source links, and privacy rules. The nine synthetic acceptance tests exercise valid publication, protected native noindex content, and rejection of broken indexing, sitemap, review-copy, source-link, fragment, and privacy conditions. They also retain the separate review-mode requirements. These commands describe the checks to run; results belong in the actual build and test reports.

Generated canonicals retain the repository’s declared `https://www.publicservicetransformation.org` host. Effective public redirects to the host without `www` are a recorded estate discrepancy. This feature does not change domains, DNS, or the estate-wide canonical policy.

## Verify the deployed edition

After deployment, run signed-out HTTP verification against the actual public routes:

```sh
python3 scripts/verify_learning_live.py --records content/learning-pages --report learning-live-check.json --attempts 12 --delay 15 --print-report
```

The post-deploy job checks out the deployed commit and runs this command. Its report is retained as a workflow artifact even when verification fails. The verifier checks all 100 pages, the hub, the parent route, robots, and sitemap. A successful local build does not establish that deployment or live verification has completed.

Retain browser evidence separately for desktop, mobile, keyboard navigation, FAQ operation, related learning, and the enquiry handoff. A build, HTTP check, and browser check establish different things; record their actual results and commit together.

## Build a local review edition

The shared renderer and `scripts/build_learning_preview.py` retain review mode for local editorial work. Review output is separate from `deploy/` and requires explicit opt-in:

```sh
python3 scripts/build_learning_preview.py --native deploy --output ../learning-review --include-review
python3 scripts/validate_learning_pages.py --site ../learning-review --records ../learning-review/learning-pages.json --report ../learning-review/review-evidence/static-results.json
python3 -m http.server 8840 --bind 127.0.0.1 --directory ../learning-review
```

Open `http://localhost:8840/learning-and-capability/explore/`. The wrapper accepts a complete native assembly. Where it contains published learning pages, it verifies the generated catalogue and file hashes before removing only the generated page indexes, hub index, and marked parent callout from its temporary copy. It then renders the review edition. The native input remains unchanged.

The wrapper fingerprints source records, review code, and the native assembly. It validates a temporary build before moving it into a fresh output directory. An identical verified output is left unchanged; a different or incomplete output is refused. Use a fresh output path after changes. The review edition has visible review notices, noindex metadata, robots exclusion, and no review routes in its sitemap. These are staging controls, not access restrictions.

## Enquiries and learning orders

Enquiry email subjects contain the learning ID. Clicking an enquiry link dispatches the local custom event `psta-learning-enquiry-intent` with `learningId` and `route`. The added script sends no network request and activates no production tracker. A click is enquiry intent, not evidence of an email sent, an enquiry received, or a qualified order.

The programme owner should classify received enquiries and qualified learning orders by ID and underlying offer. Any production analytics integration needs its own agreed implementation and verification. No authorised search-query or analytics export was available for the page architecture; editorial buyer questions and public programme vocabulary are not measured search volumes.

## Maintain the offer boundary

Keep availability, dates, fees, support, materials use, and any accreditation wording accurate for the actual provision. An enquiry does not reserve a place. Learner applications demonstrate practice; they do not include independent assurance or an implementation workforce by implication. Any additional delivery support has its own scope and owner.

Serialise shared website and deployment changes with learner-delivery, estate-integration, and community-subsite owners. Preserve protected learner access and established public routes. Keep versioned source, build reports, live verification, and release receipts together; do not treat documentation as proof that a push, workflow, or deployment has occurred.
