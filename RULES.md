# Rules for working in this repo (fieldserve-ingestion)

FieldServe AI: a field-service assistant. This repo loads the knowledge (manuals, SOPs, bulletins) into PostgreSQL so
the backend can search it. Owner: M1. Read `ingestion_plan/01_INGESTION_GUIDE.md` first; it is the current plan.

## Rules
1. No secrets, keys or connection strings in the repo, in logs or in reports. Settings come from `.env` (never committed).
2. No documents of the corpus and no dataset files in this repo (it has been public on GitHub).
3. No shell scripts or Makefile. Anything repeatable is a Python program.
4. Azure costs money: tests use the Fake embedder. Real calls only in an explicit run or an opt-in smoke test.
5. Never write Fake vectors to a hosted database (the code must refuse).
6. Keep chunk ids stable: a re-run of the same files changes nothing.
7. A new dependency needs M1's approval. A contract change (C2) needs the backend side in the same step.
8. Small, plain code with short comments that say why. Every step has a test for the good and the bad case.
9. Log every decision in the backend repo, `team/DECISIONS.md` (the team's one decision log).
10. Branch `feature/<name>`; commit locally; push only when M1 says so.
