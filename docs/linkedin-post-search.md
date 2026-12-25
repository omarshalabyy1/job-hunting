# LinkedIn hiring-post search

Apify actor `harvestapi/linkedin-post-search` (no login). Tested 2026-12-24. Not yet a step of the daily run.

## Rules
- At most 5 `OR` / `AND` / `NOT` in one query. 6, 7, 8 and 9 returned 0 results; 5 and fewer returned posts.
- "hiring" words drop some real posts, so the titles + hiring queries run next to the plain ones, not instead.
- Arabic queries returned 0 in every try.

## Queries (`postedLimit: 24h`, `sortBy: date`, `maxPosts: 100`)

| Name | Query | Posts, 24 h to 2026-12-24 |
|---|---|---|
| Data roles | `("data engineer" OR "data analyst" OR "BI developer") (Egypt OR Cairo OR Egyptian)` | 29 |
| BI tools | `("Power BI" OR "business intelligence" OR "BI engineer") (Egypt OR Cairo OR Egyptian)` | 44 |
| AI roles | `("AI engineer" OR "AI engineering" OR "AI automation" OR "ML engineer") (Egypt OR Cairo)` | 37 |
| Cairo, no role in text | `(roles OR positions OR openings) Cairo "send your CV"` | 74 |

No query hit the 100 cap. 184 posts cost $0.37 at $0.002 a post.

Added on Omar's ask, same settings (titles + hire or hiring):

```text
("data engineer" OR "data analyst" OR "BI developer") (hire OR hiring) (Egypt OR Cairo)
("Power BI" OR "business intelligence" OR "BI engineer") (hire OR hiring) (Egypt OR Cairo)
("AI engineer" OR "AI engineering" OR "AI automation" OR "ML engineer") (hire OR hiring) (Egypt OR Cairo)
```

Same 24 h: they returned 7, 12 and 8 posts (the plain ones 29, 44 and 37). The first one lost 2 data jobs the plain one found (maids.cc, Coca-Cola HBC), and none of the three found the Emergent Data post.

## Tested on Omar's saved posts (query limited to the post's author)
Returned: Prinkipia, Emergent Data, CDS Solutions, a junior AI engineer post. Missed: NOK, Daleel. Not found on LinkedIn by a lookup, so untested: Sakkary, DEFI, PwC ETIC, IntegCubes. The "Cairo, no role" query was written from the Prinkipia post and tested on that post only.

## Still missed
- Posts that name no Egyptian place (NOK AI Engineer on LinkedIn; DEFI, IntegCubes, PwC ETIC on the text typed from the screenshots). `("data analyst" OR "data engineer" OR "BI developer" OR "Power BI") ("updated CV" OR "send your CV")` returned 100 posts covering about 6 hours, 12 passing the rules, $0.20. Possible fix: a company watchlist (`authorUrls`, 10 a run).
- A job named only inside an image or a job card. "Cairo, no role" returns the post; `social.role_in` then drops it.
- AI roles are not in `settings.yaml` roles, so the radar's rules drop them.
