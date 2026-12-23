# SEO and GEO rules

Follow these rules when you change the README or public documentation. SEO is being found in
search results. GEO (generative engine optimization) is being found and cited in
AI answers. Google treats them as the same work, because its AI answers draw on its
normal search index. No rule here can promise indexing, ranking or a citation, so
never report one unless you have observed it.

## In this repository

- **Do not make the biology look more certain than it is.** This outranks every rule below.
  Computational results are hypotheses, and titles and summaries must say so.
- Follow the [claim levels](../evidence/PROOF_LADDER.md). `scripts/safety/check_claims.py` screens
  wording, but passing it does not prove that a claim is sound.
- Do not optimize hazardous or restricted material for discovery. See
  [SAFETY.md](../../SAFETY.md).
- Keep [CITATION.cff](../../CITATION.cff) correct, so people and tools cite the project properly.

## Content

1. **One page, one question.** Give each page a single topic that a real reader has.
   Do not make extra pages for different wordings of the same question; Google's
   spam policy covers that.
2. **Answer first.** Put the direct answer or finding in the opening paragraph, then
   the evidence, then the limits. Use headings that say what the section contains.
3. **Publish what only this project can.** Original data, methods, negative results
   and first-hand checks are worth citing. A summary of other pages is not.
4. **Make claims citable.** State the number, unit, date and source next to the claim,
   so a quoted sentence stays true on its own. Link to the primary source.
5. **Keep the uncertainty in the sentence.** Titles, descriptions and structured data
   must be no stronger than the page: a draft is called a draft everywhere.
6. **Say who and when.** Show the responsible author or project, how AI was used, and
   a real last-changed date. Never change a date without changing the content.
7. **Write for people.** Do not add keyword lists, split text into fragments, write
   separate text for AI systems, hide text, or address instructions to AI models.

## Being found on GitHub

8. Keep the README's first paragraph a plain statement of what this is, who it is for and
   what it does not claim. It is the text search engines and AI answers quote most.
9. Use one `#` heading per file and specific headings below it. Link related documents
   with descriptive text, using relative links that work on GitHub.
10. Keep the repository description, website field and topics accurate. The owner changes
    these settings.
11. Give data and results stable paths. If a file must move, update every link to it.
12. Put important facts in text, not only in images, and give images useful `alt` text.

## If a website is added

There is no website today, so there is nothing for IndexNow to announce: the protocol needs
a key file on a host the project controls, which github.com is not. Publishing a site is an
owner decision. If one is approved, it must have all of these from the first deployment:

13. A unique title, description, `<h1>` and absolute canonical URL on every page, with the
    main text in the HTML and JSON-LD that matches what is visible.
14. A sitemap of canonical, indexable pages with true `lastmod` dates, submitted in Google
    Search Console and Bing Webmaster Tools.
15. `noindex` on drafts and unreviewed material.
16. A build check that fails when rules 13 to 15 are broken.
17. A post-deployment IndexNow job that sends only added, changed and removed pages. Copy
    the tested one from [Bridge](https://github.com/streamentry/Bridge/blob/main/scripts/indexnow.mjs).

On a `github.io` project path, a project-level `robots.txt` has no effect; crawlers read
only the file at the root of the host. `llms.txt` is optional, and Google Search ignores it.

## Sources

Checked on 23 December 2026. Check them again before changing a rule.

- [Google: optimizing for generative AI features](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide)
- [Google: spam policies](https://developers.google.com/search/docs/essentials/spam-policies)
- [IndexNow: documentation](https://www.indexnow.org/documentation) and [FAQ](https://www.indexnow.org/faq)
- [Bing: sitemaps and dates in AI search](https://blogs.bing.com/webmaster/July-2025/Keeping-Content-Discoverable-with-Sitemaps-in-AI-Powered-Search)
- [OpenAI crawlers](https://developers.openai.com/api/docs/bots), [Anthropic crawlers](https://support.claude.com/en/articles/8896518-does-anthropic-crawl-data-from-the-web-and-how-can-site-owners-block-the-crawler) and [Perplexity crawlers](https://docs.perplexity.ai/guides/bots)
