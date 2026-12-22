import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ecodesign.acts import LANGS
from ecodesign.agent import Agent
from ecodesign.chunks import load, save
from ecodesign.config import Settings
from ecodesign.embed import E5Embedder
from ecodesign.evaluate import evaluate_search, is_correct, load_questions
from ecodesign.fetch import fetch_corpus
from ecodesign.index import build_index, open_pool
from ecodesign.llm import OpenAIChat
from ecodesign.search import MODES, Searcher, open_searcher


def _eval_search(searcher: Searcher, split: str, misses: bool) -> None:
    questions = [q for q in load_questions() if q.split == split and q.expected]
    print(f"{len(questions)} questions ({split})")
    print("mode      recall@1  recall@3  recall@6  recall@10  MRR")
    for mode in MODES:
        result = evaluate_search(searcher, questions, mode)
        recalls = "  ".join(f"{result.recall(k):8.0%}" for k in (1, 3, 6, 10))
        print(f"{mode:8}  {recalls}   {result.mrr:.2f}")
        if misses:
            for q in questions:
                if (rank := result.ranks[q.id]) is None or rank > 6:
                    print(f"    {q.id} rank={rank} {q.question}")


def _eval_answers(agent: Agent, split: str, out: Path) -> None:
    questions = [q for q in load_questions() if q.split == split]
    rows: list[dict[str, Any]] = []
    with ThreadPoolExecutor(4) as executor:
        answers = executor.map(lambda q: agent.ask(q.question, q.lang), questions)
        for q, answer in zip(questions, answers, strict=True):
            correct = is_correct(q, answer)
            row = {"id": q.id, "question": q.question, "correct": correct}
            rows.append(row | answer.model_dump())
            print("ok   " if correct else "WRONG", q.id, q.question, "->", answer.text, flush=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    right = sum(row["correct"] is True for row in rows)
    print(f"{right} of {len(rows)} correct ({split}); details in {out}")
    tokens = [sum(row[key] for row in rows) for key in ("input_tokens", "output_tokens")]
    print(f"{tokens[0]} input and {tokens[1]} output tokens")


def main() -> None:
    parser = argparse.ArgumentParser(prog="ecodesign")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download the regulations again and update corpus.jsonl")
    commands.add_parser("index", help="build the search index in the database")
    search = commands.add_parser("search", help="search without a language model")
    search.add_argument("query")
    search.add_argument("--lang", choices=LANGS, default="pl")
    search.add_argument("--act")
    search.add_argument("--mode", choices=MODES, default="reranked")
    ask = commands.add_parser("ask", help="answer a question with the language model")
    ask.add_argument("question")
    ask.add_argument("--lang", choices=LANGS, default="pl")
    evaluate = commands.add_parser("eval-search", help="measure search on evals/questions.json")
    evaluate.add_argument("--split", choices=("dev", "test"), default="dev")
    evaluate.add_argument("--misses", action="store_true", help="list questions without a hit")
    answers = commands.add_parser("eval-answers", help="measure answers; uses the language model")
    answers.add_argument("--split", choices=("dev", "test"), default="dev")
    answers.add_argument("--out", type=Path, default=Path("evals/answers.json"))
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.command == "fetch":
        chunks = fetch_corpus()
        save(chunks)
        print(f"Saved {len(chunks)} chunks")
        return
    settings = Settings()
    if args.command == "index":
        chunks = load()
        embedder = E5Embedder(settings.embedding_model, settings.model_cache)
        with open_pool(settings.database_url) as pool, pool.connection() as connection:
            build_index(connection, chunks, embedder)
        print(f"Indexed {len(chunks)} chunks with {embedder.name}")
        return
    with open_searcher(settings) as searcher:
        if args.command == "eval-search":
            _eval_search(searcher, args.split, args.misses)
        elif args.command == "eval-answers":
            today = datetime.now(UTC).date().isoformat()
            _eval_answers(Agent(searcher, OpenAIChat(settings), today), args.split, args.out)
        elif args.command == "ask":
            today = datetime.now(UTC).date().isoformat()
            answer = Agent(searcher, OpenAIChat(settings), today).ask(args.question, args.lang)
            print(answer.text)
            for citation in answer.citations:
                print(f'\n  "{citation.quote}"\n  {citation.act}, {citation.place}')
        else:
            for chunk in searcher.search(args.query, args.lang, args.act, mode=args.mode):
                print(f"[{chunk.id}] {chunk.act} {chunk.title}\n    {chunk.text[:200]}\n")
