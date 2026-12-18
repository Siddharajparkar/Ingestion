# Test plan
All tests run without Azure and without the real documents. They use small made-up files.

| Area | Good case | Bad case |
|---|---|---|
| Loader | every file once, right tags | missing tag, duplicate doc_id, path outside the folder |
| Parser | headings give stable section_ref; tables and warnings kept | damaged file, no headings, empty page |
| Chunker | size and overlap; ids stable | chunk would cross a section; empty section |
| Tagging | role, product, canary | unknown access label |
| Embedding | batches of 16; order kept | rate limit, wrong vector size |
| Store | replace in one transaction | failure in the middle leaves the old version |
| Pipeline | second run writes nothing; changed file only | one bad file, others still load; two runs at once |
| Safety | Fake allowed locally | Fake refused for a hosted database; no secrets in logs |
| Contract (672) | table columns and chunk id match C2 | a changed column breaks the test |
| Access | customer search never returns restricted text | canary planted in a restricted file |
| Parity (548) | Fake and Azure give the same chunk ids | opt-in Azure smoke test, one tiny call |

**Acceptance on real data:** 161 of 161 cited sections present, 0 orphans, 10 spot searches return the right section,
5 questions answered by the backend with correct citations.
