"""Command line: `lexagent ingest`, `lexagent ask "..."`, `lexagent serve`."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .config import get_settings


def cmd_ingest(args) -> None:
    from .ingest.chunker import chunk_regulation, save_chunks
    from .ingest.download import download_all
    from .retrieval import vector_cache
    from .retrieval.hybrid import HybridRetriever

    s = get_settings()
    chunks = []
    for path in download_all(s.raw_dir, args.only or None, force=args.force):
        reg = path.stem
        cs = chunk_regulation(path.read_text(encoding="utf-8"), reg)
        print(f"  {reg:7s} {len(cs):5d} chunks  ({path})")
        chunks += cs
    save_chunks(chunks, s.chunks_path)
    cache = vector_cache.load(Path(args.vectors), s.embedding_model) if args.vectors else {}
    print(f"Indexing {len(chunks)} chunks with {s.embedding_model} ... (first run downloads the model)")
    r = HybridRetriever.build(chunks, s, cache=cache)
    if args.save_vectors:
        vector_cache.save(Path(args.save_vectors), s.embedding_model, [c.embed_text() for c in chunks], r.vectors)
        print(f"Saved vectors to {args.save_vectors}/")
    print(f"Index ready in {s.data_dir}/")


def cmd_ask(args) -> None:
    from .agent import run

    res = run(args.question)
    if args.trace:
        for t in res["trace"]:
            print(f"· {t['step']:<10} {t['ms']:>6} ms  " + json.dumps({k: v for k, v in t.items() if k not in ('step', 'ms')}, ensure_ascii=False)[:160])
        print()
    print(res["answer"])
    if res.get("sources"):
        print("\nSources:")
        for src in res["sources"]:
            print(f"  [{src['n']}] {src['citation']}  {src.get('url', '')}")


def cmd_serve(args) -> None:
    import uvicorn
    uvicorn.run("lexagent.api:app", host=args.host, port=args.port)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="lexagent", description="Agentic RAG for EU regulatory compliance")
    sub = p.add_subparsers(dest="cmd", required=True)

    i = sub.add_parser("ingest", help="download EUR-Lex texts, chunk and index them")
    i.add_argument("--only", nargs="*", help="regulation ids, e.g. ai_act gdpr")
    i.add_argument("--force", action="store_true", help="re-download even if cached")
    i.add_argument("--vectors", metavar="DIR", help="reuse saved vectors for unchanged chunks (e.g. deploy/index)")
    i.add_argument("--save-vectors", metavar="DIR", help="save all vectors to DIR for later --vectors runs")
    i.set_defaults(fn=cmd_ingest)

    a = sub.add_parser("ask", help="ask a question")
    a.add_argument("question")
    a.add_argument("--trace", action="store_true", help="print the agent's steps")
    a.set_defaults(fn=cmd_ask)

    sv = sub.add_parser("serve", help="run the FastAPI server")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8000)
    sv.set_defaults(fn=cmd_serve)

    args = p.parse_args(argv)
    try:
        args.fn(args)
    except (RuntimeError, FileNotFoundError) as e:
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    main()
