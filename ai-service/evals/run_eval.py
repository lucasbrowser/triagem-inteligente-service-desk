"""Avaliação simples da classificação.  Uso (dentro de ai-service): python -m evals.run_eval

Amplie o dataset com chamados reais (anonimizados) e adicione métricas de RAG (RAGAS/LangSmith).
"""
import json
from pathlib import Path

from app import llm

rows = [json.loads(line) for line in Path("evals/dataset.jsonl").read_text(encoding="utf-8").splitlines() if line]
hits = 0
for r in rows:
    got = llm.classify(f"{r['subject']}\n\n{r['body']}").category
    ok = got == r["expected_category"]
    hits += ok
    print(("OK  " if ok else "ERRO"), r["subject"], "->", got, f"(esperado {r['expected_category']})")
print(f"\nacurácia: {hits}/{len(rows)}")
