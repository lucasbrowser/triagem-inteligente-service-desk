"""Avaliação da recuperação: baseline (vector) × lexical × híbrida [× híbrida+reordenação].

Uso (dentro de ai-service, com o Postgres do compose acessível em DATABASE_URL):

    python -m evals.run_retrieval_eval
    python -m evals.run_retrieval_eval --modes vector,lexical,hybrid,hybrid_rerank --out evals/results/x.json

A base `kb/` é ingerida numa coleção isolada (eval_<coleção>), sem tocar na base do serviço.
Métricas por documento (trechos do mesmo documento contam uma vez): hit@1/3/5, MRR@5 e latência
(média/p95 total e sem o tempo de gerar o vetor da consulta — critério da D3).
"""
import argparse
import json
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from evals.metrics import dedupe_by_doc, mean, p95, reciprocal_rank

ALL_MODES = ("vector", "lexical", "hybrid", "hybrid_rerank")
# Escopo de acesso da avaliação (spec 002): por padrão, todas as tags (supervisor de todas as equipes),
# para que as métricas continuem comparáveis às da spec 001.
STAFF_CONTEXT = {"role": "SUPERVISOR", "teams": ["infraestrutura", "aplicacoes", "acessos"]}
DEFAULT_MODES = ("vector", "lexical", "hybrid")


@dataclass(frozen=True)
class Outcome:
    doc_ids: list[str]  # na ordem devolvida (pode repetir documento)
    total_ms: float
    embed_ms: float = 0.0


SearchFn = Callable[[str, str | None], Outcome]


# ------------------------------------------------------------------ núcleo (puro)
def _quality(ranks: list[int | None], k: int) -> dict:
    def hit(n):
        return mean([1.0 if r is not None and r <= n else 0.0 for r in ranks])

    return {
        "n": len(ranks),
        "hit@1": hit(1),
        "hit@3": hit(3),
        "hit@5": hit(5),
        f"mrr@{k}": mean([1.0 / r if r is not None and r <= k else 0.0 for r in ranks]),
    }


def _first_relevant_rank(doc_ids: list[str], relevant: set[str], k: int) -> int | None:
    ranked = dedupe_by_doc(doc_ids)
    rr = reciprocal_rank(ranked, relevant, k)
    if rr:
        return round(1 / rr)
    return None


def evaluate(rows: list[dict], search_fns: Mapping[str, SearchFn], *, k: int, warmup: int) -> dict:
    report: dict = {"meta": {"queries": len(rows), "k": k, "warmup": warmup}, "modes": {}}
    for mode, fn in search_fns.items():
        for row in rows[:warmup]:  # aquecimento: carrega caches/modelos, fora da medição
            fn(row["query"], row["category"])

        ranks, per_query, totals, excl_embed = [], {}, [], []
        by_kind: dict[str, list[int | None]] = {}
        for row in rows:
            out = fn(row["query"], row["category"])
            rank = _first_relevant_rank(out.doc_ids, set(row["relevant_doc_ids"]), k)
            ranks.append(rank)
            per_query[row["id"]] = rank
            by_kind.setdefault(row["kind"], []).append(rank)
            totals.append(out.total_ms)
            excl_embed.append(out.total_ms - out.embed_ms)

        report["modes"][mode] = {
            "quality": _quality(ranks, k),
            "by_kind": {kind: _quality(r, k) for kind, r in sorted(by_kind.items())},
            "latency_ms": {
                "n": len(totals),
                "mean": round(mean(totals), 2),
                "p95": round(p95(totals), 2),
                "mean_excl_embed": round(mean(excl_embed), 2),
                "p95_excl_embed": round(p95(excl_embed), 2),
            },
            "per_query": per_query,
        }
    return report


def format_table(report: dict) -> str:
    k = report["meta"]["k"]
    lines = [
        f"| modo | hit@1 | hit@3 | hit@5 | MRR@{k} | MRR literal | MRR paráfrase | lat. média (ms) | "
        "lat. p95 (ms) | p95 sem embedding (ms) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for mode, r in report["modes"].items():
        q, lat, kinds = r["quality"], r["latency_ms"], r["by_kind"]
        lit = kinds.get("literal", {}).get(f"mrr@{k}", 0.0)
        par = kinds.get("paraphrase", {}).get(f"mrr@{k}", 0.0)
        lines.append(
            f"| {mode} | {q['hit@1']:.3f} | {q['hit@3']:.3f} | {q['hit@5']:.3f} | {q[f'mrr@{k}']:.3f} | "
            f"{lit:.3f} | {par:.3f} | {lat['mean']:.1f} | {lat['p95']:.1f} | {lat['p95_excl_embed']:.1f} |"
        )
    return "\n".join(lines)


def write_json(report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ integração com o serviço
def _build_search_fns(modes: list[str], k: int, access_tags: list[str]) -> dict[str, SearchFn]:
    from app.config import settings
    from app.rag import retriever
    from app.rag.lexical import lexical_search
    from app.rag.store import embeddings

    def from_trace(results, trace) -> Outcome:
        return Outcome(
            doc_ids=[d["doc_id"] for d in results],
            total_ms=trace.timings_ms.get("total", 0.0),
            embed_ms=trace.timings_ms.get("embed", 0.0),
        )

    def vector(query, category):
        return from_trace(*retriever.search_with_trace(query, category=category, k=k, access_tags=access_tags, mode="vector"))

    def hybrid(query, category):
        return from_trace(*retriever.search_with_trace(
            query, category=category, k=k, access_tags=access_tags, mode="hybrid", rerank=False
        ))

    def lexical(query, category):  # diagnóstico: só o ramo de termos
        start = time.perf_counter()
        qvec = embeddings().embed_query(query)
        embed_ms = (time.perf_counter() - start) * 1000
        hits = lexical_search(
            query, qvec, retriever.build_filters(category), settings.retrieval_candidates, access_tags
        )
        total_ms = (time.perf_counter() - start) * 1000
        return Outcome([h.metadata.get("doc_id", "") for h in hits][: k * 4], total_ms, embed_ms)

    fns: dict[str, SearchFn] = {"vector": vector, "lexical": lexical, "hybrid": hybrid}

    if "hybrid_rerank" in modes:
        try:
            import fastembed  # noqa: F401
        except ImportError:
            print("aviso: fastembed não instalado; modo hybrid_rerank ignorado", file=sys.stderr)
        else:
            from app.rag.rerank import get_reranker, warmup

            reranker = get_reranker(settings.rerank_model)
            warmup(reranker)

            def hybrid_rerank(query, category):
                return from_trace(
                    *retriever.search_with_trace(
                        query,
                        category=category,
                        k=k,
                        access_tags=access_tags,
                        mode="hybrid",
                        rerank=True,
                        reranker=reranker,
                    )
                )

            fns["hybrid_rerank"] = hybrid_rerank
    return {m: fns[m] for m in modes if m in fns}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--modes", default=",".join(DEFAULT_MODES), help=f"subconjunto de {','.join(ALL_MODES)}")
    parser.add_argument("--dataset", default="evals/retrieval_dataset.jsonl")
    parser.add_argument("--kb", default="kb", help="pasta da base de conhecimento a ingerir")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--out", default=None, help="arquivo JSON de saída")
    args = parser.parse_args(argv)

    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    unknown = set(modes) - set(ALL_MODES)
    if unknown:
        parser.error(f"modos desconhecidos: {sorted(unknown)}")

    from app.auth.access import allowed_tags
    from app.config import settings
    from app.rag import store
    from app.rag.ingest import ingest_folder

    settings.kb_collection = f"eval_{'kb_fake' if settings.fake_llm else 'kb'}"
    store.vector_store.cache_clear()
    print(f"coleção de avaliação: {settings.collection_name} (FAKE_LLM={settings.fake_llm})")
    ingest_folder(args.kb)

    rows = [json.loads(line) for line in Path(args.dataset).read_text(encoding="utf-8").splitlines() if line.strip()]
    report = evaluate(rows, _build_search_fns(modes, args.k, allowed_tags(STAFF_CONTEXT)), k=args.k, warmup=args.warmup)
    report["meta"].update(
        {
            "fake_llm": settings.fake_llm,
            "collection": settings.collection_name,
            "retrieval_candidates": settings.retrieval_candidates,
            "rrf_k": settings.rrf_k,
            "weights": {"vector": settings.hybrid_vector_weight, "lexical": settings.hybrid_lexical_weight},
            "rerank_model": settings.rerank_model if "hybrid_rerank" in report["modes"] else None,
            "rerank_candidates": settings.rerank_candidates,
        }
    )

    print()
    print(format_table(report))
    if args.out:
        write_json(report, Path(args.out))
        print(f"\nJSON: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
