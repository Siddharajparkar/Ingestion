# Dependencies

## Needed from people
| # | What | From | Needed by | If late |
|---|---|---|---|---|
| 1 | The dataset folder `fieldserve_synthetic_data_v3` (the original zip) | M1 / M5 | Phase 0 | Build with made-up samples; the parser cannot be finished |
| 2 | Azure OpenAI embedding deployment name and key (kept only in `.env`) | M1 / M5 | Phase 5 (smoke test in 3) | Stay on the Fake embedder |
| 3 | Hosted PostgreSQL 16: host, `vector` allowed, firewall open for the laptop, admin login for the first setup | M5 (task 101) | Phase 5 | Stay on the local database |
| 4 | Seed data loaded in the same database (catalogue, work orders) | M5 | 546, 601 | Documents load without it; spot questions are weaker |
| 5 | Make this GitHub repo private | M1 | before any push | Do not push |

## Decisions (M1, 13 Dec 2026, D-088 and D-089)
| # | Question | Answer |
|---|---|---|
| A | Who may read the dataset's `restricted` documents? | Certified engineers and service leads (`acl_role = restricted`; needs BD-5) |
| B | May customers read any document? | No. Manuals, SOPs and public bulletins get `acl_role = engineer` |
| C | Load the past work orders as approved cases? | Yes |

## Work needed in the backend repo (part of "end to end")
| ID | Work | Why |
|---|---|---|
| BD-1 | A program `scripts/load_history_cases.py`: read the work order history, deduplicate, insert as resolved cases, publish to `kb` with the backend's own code | Cases live in `app.*`, which the ingest login may not write |
| BD-2 | The `ingest_run` job must stop reporting "done" while it does nothing: fail it with a clear message | Today an upload on the web page looks loaded although nothing was loaded |
| BD-5 | Certification check: an engineer reads a restricted chunk only while holding every certification listed for that document (`document_acl.csv`), not expired. Needs certification tables, the rule in the search query and row-level security, and the canary check. Contract C2 changes. **Design not yet approved** | The backend has no certification data or check today. Until BD-5 exists, engineers see no restricted chunk |
| BD-3 | Run `db_init.py` and `alembic upgrade head` on the hosted database (branch with migrations 0001 to 0005) | The tables must exist first. **Fixed 13 Dec (D-092):** `db_init.py` now gives `migrator` the CREATE right, so `alembic upgrade head` works as `migrator`. Not yet run on the hosted server |
| BD-4 | Same embedding deployment in the backend's settings | Otherwise search returns wrong results |

## Because the pipeline is not deployed
Files uploaded on the Knowledge page (tasks 727, 728) are **not** processed automatically. To load one, put it in the
corpus folder and run the command. Task 600's "job runs on the app server" is not done; say so at the demo.

## Approved Python packages (M1, D-088)
| Package | Used for |
|---|---|
| `pdfplumber` | read the PDF documents |
| `psycopg` | talk to PostgreSQL |
| `openai` | Azure OpenAI embeddings |
| `pgserver` (development only) | a local PostgreSQL with pgvector, no Docker; needs Python below 3.13 |
| `pytest`, `ruff` (development only) | tests and lint |

Anything else needs approval.
