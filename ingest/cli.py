"""Command line: run, run --doc <id>, run --dry-run, add <file>, remove, restore, verify, validate.

Exit codes: 0 all good, 1 some documents failed, 2 wrong settings or not possible (nothing written).
"""

import argparse
import sys
from collections.abc import Mapping
from pathlib import Path

import psycopg

from ingest import pipeline
from ingest.chunking import chunk_document, estimate_tokens
from ingest.config import Settings, SettingsError, environment, load_settings
from ingest.embedding import create_embedder, embedder_name
from ingest.loaders.metadata import (
    ADD_ACCESS_ROLES,
    DOC_TYPES,
    ManifestError,
    entry_from_file,
    load_documents,
)
from ingest.models import DocumentEntry
from ingest.parsers import ParseError, parse
from ingest.providers.pgvector import PgVectorStore
from ingest.tagging import TaggingError, tag

OK, SOME_FAILED, BAD_SETTINGS = 0, 1, 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fieldserve-ingest")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="load the documents")
    run.add_argument("--doc", help="only this document id")
    run.add_argument("--dry-run", action="store_true", help="write nothing, call nothing paid")
    run.add_argument("--corpus", help="folder with the documents (default: CORPUS_DIR)")
    run.add_argument("--force", action="store_true", help="load even if the file did not change")

    add = sub.add_parser("add", help="load one file (used by the backend upload)")
    add.add_argument("file", help="path of the file (.pdf, .md, .txt or .html)")
    add.add_argument("--id", required=True, dest="doc_id", help="document id (letters, digits)")
    add.add_argument("--type", required=True, dest="doc_type", choices=sorted(DOC_TYPES.values()))
    add.add_argument("--title", required=True)
    add.add_argument("--product", required=True, help="product model id")
    add.add_argument("--access", default="engineer", choices=sorted(ADD_ACCESS_ROLES))
    add.add_argument("--doc-version", default="1", dest="doc_version", help="version or revision")
    add.add_argument("--certs", default="", help="certificates needed to read it, e.g. HV-1;RAD-2")
    add.add_argument("--dry-run", action="store_true", help="write nothing, call nothing paid")
    add.add_argument("--force", action="store_true", help="load even if the file did not change")

    for name, text in (("remove", "take a document out of search (kept, can be restored)"),
                       ("restore", "put a removed document back into search")):
        one = sub.add_parser(name, help=text)
        one.add_argument("doc_id")

    sub.add_parser("verify", help="check that everything loaded is searchable; writes nothing")

    check = sub.add_parser("validate", help="check the settings; writes nothing")
    check.add_argument("--corpus", help="folder with the documents (default: CORPUS_DIR)")
    return parser


def _documents(settings: Settings, only: str | None = None) -> list[DocumentEntry]:
    if settings.corpus_dir is None:
        raise SettingsError("give --corpus <folder> or set CORPUS_DIR")
    documents = load_documents(settings.corpus_dir)
    if only:
        documents = [d for d in documents if d.doc_id == only]
        if not documents:
            raise SettingsError(f"no document with id {only}")
    return documents


def _check_database(settings: Settings) -> None:
    try:
        store = PgVectorStore(settings.database_url, embedder_is_fake=settings.embedder == "fake")
        problems = store.check()
    except ValueError as exc:  # Fake embedder with a hosted database
        raise SettingsError(str(exc)) from exc
    except psycopg.Error as exc:  # the driver's message is not shown: it can hold the address
        raise SettingsError("cannot connect to the database (DATABASE_URL_INGEST)") from exc
    if problems:
        raise SettingsError("the database does not fit contract C2: " + "; ".join(problems))
    print("database: tables fit contract C2")


def _dry_run(documents: list[DocumentEntry]) -> int:
    """Read and cut every document; a bad file is reported and the others go on."""
    failed, count, tokens = 0, 0, 0
    for d in documents:
        try:
            sections = parse(d)
            chunks, empty = chunk_document(d, sections)
            chunks = tag(chunks)
        except (ParseError, TaggingError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            failed += 1
            continue
        count += len(chunks)
        tokens += sum(estimate_tokens(c.text) for c in chunks)
        print(f"  {d.doc_id:<22} {d.doc_type:<9} {d.acl_role:<11} {d.product_id}: "
              f"{len(sections)} sections, {len(chunks)} chunks")
        if empty:
            print(f"    sections with no text: {', '.join(empty)}")
    print(f"total: {count} chunks, about {tokens} tokens; {failed} documents failed")
    return SOME_FAILED if failed else OK


def _load(settings: Settings, env: Mapping[str, str], documents: list[DocumentEntry],
          force: bool) -> int:
    """The real run: embeds (costs money with EMBEDDER=azure) and writes to the database."""
    if not settings.database_url:
        raise SettingsError("set DATABASE_URL_INGEST to load documents")
    _check_database(settings)  # also refuses the Fake embedder on a hosted database
    store = PgVectorStore(settings.database_url, embedder_is_fake=settings.embedder == "fake")
    name = embedder_name(settings, env)
    _check_same_embedder(store, name, force)
    if settings.embedder != "fake":  # a paid run: say how much text goes to the model first
        print(f"about {_estimate(documents)} tokens to embed (fewer if files did not change)")
    embedder = create_embedder(settings, env)
    print(f"loading {len(documents)} documents; embedder {name}")
    try:
        report = pipeline.run(documents, embedder, store, force=force, embedder_name=name)
    except psycopg.Error as exc:  # the driver's message is not shown: it can hold the address
        raise SettingsError("the database stopped answering during the run") from exc
    for line in report.failures:
        print(f"error: {line}", file=sys.stderr)
    print(f"loaded {report.loaded}, skipped {report.skipped}, failed {report.failed}; "
          f"chunks written {report.chunks_written}, removed {report.chunks_deleted}; "
          f"about {report.estimated_tokens} tokens; run {report.run_id}")
    return SOME_FAILED if report.failed else OK


def _set_removed(settings: Settings, doc_id: str, removed: bool) -> int:
    if not settings.database_url:
        raise SettingsError("set DATABASE_URL_INGEST")
    store = PgVectorStore(settings.database_url, embedder_is_fake=False)
    try:
        changed = store.set_removed(doc_id, removed)
    except psycopg.Error as exc:
        raise SettingsError("cannot connect to the database (DATABASE_URL_INGEST)") from exc
    if not changed:
        state = "active" if removed else "removed"
        print(f"error: {doc_id} is not an {state} document", file=sys.stderr)
        return SOME_FAILED
    print(f"{doc_id} {'removed from' if removed else 'restored to'} search")
    return OK


def _check_same_embedder(store: PgVectorStore, name: str, force: bool) -> None:
    """Vectors from two models cannot be compared, so search would quietly go wrong (I-6)."""
    try:
        before = store.last_embedder()
    except psycopg.Error as exc:
        raise SettingsError("cannot connect to the database (DATABASE_URL_INGEST)") from exc
    if before and before != name and not force:
        raise SettingsError(
            f"the passages in the database were embedded with {before}, this run uses {name}. "
            "Mixing them breaks search. Run with --force to embed again, then load the uploads "
            "again the same way, and check with `verify`.")


def _estimate(documents: list[DocumentEntry]) -> int:
    tokens = 0
    for d in documents:
        try:
            chunks, _ = chunk_document(d, parse(d))
        except (ParseError, TaggingError):
            continue  # it will fail in the run and be reported there
        tokens += sum(estimate_tokens(c.text) for c in chunks)
    return tokens


def _verify(settings: Settings, env: Mapping[str, str]) -> int:
    """Everything active is searchable: passages present, vectors of the right size, leak-check
    tokens on restricted passages, keyword index filled, one embedder for all."""
    if not settings.database_url:
        raise SettingsError("set DATABASE_URL_INGEST")
    store = PgVectorStore(settings.database_url, embedder_is_fake=False)
    try:
        problems, documents, passages = store.problems()
        before = store.last_embedder()
    except psycopg.Error as exc:
        raise SettingsError("cannot connect to the database (DATABASE_URL_INGEST)") from exc
    name = embedder_name(settings, env)
    if before and before != name:
        problems.append(f"the passages were embedded with {before}, "
                        f"but EMBEDDER gives {name}; "
                        "questions would be embedded with another model than the passages")
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    print(f"verify: {documents} active documents, {passages} passages, "
          f"embedder {before or 'unknown'}; {len(problems)} problems")
    return SOME_FAILED if problems else OK


def main(argv: list[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        env = environment() if env is None else env
        settings = load_settings(env, getattr(args, "corpus", None))
        if args.command == "validate":
            print(f"settings ok; embedder: {settings.embedder}")
            if settings.corpus_dir:
                print(f"corpus: {len(_documents(settings))} documents")
            if settings.database_url:
                _check_database(settings)
            return OK
        if args.command == "verify":
            return _verify(settings, env)
        if args.command in ("remove", "restore"):
            return _set_removed(settings, args.doc_id, args.command == "remove")
        if args.command == "add":
            documents = [entry_from_file(
                Path(args.file), doc_id=args.doc_id, doc_type=args.doc_type, title=args.title,
                product_id=args.product, access=args.access, version=args.doc_version,
                required_certs=args.certs)]
        else:
            documents = _documents(settings, args.doc)
        if not args.dry_run:
            return _load(settings, env, documents, args.force)
        print(f"dry run: {len(documents)} documents; embedder {settings.embedder}; nothing written")
        return _dry_run(documents)
    except (SettingsError, ManifestError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return BAD_SETTINGS


if __name__ == "__main__":
    sys.exit(main())
