# Ecodesign assistant

[![CI](https://github.com/wozniczu/ecodesign-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/wozniczu/ecodesign-assistant/actions/workflows/ci.yml)

Answers questions about EU ecodesign and energy labelling rules for televisions, monitors,
smartphones, tablets and standby power, in Polish and English. Every answer comes with quotes, and
the code checks that each quote really is in the regulation. If it is not, the answer is not shown.

## How it works

1. **Data.** Five regulations are downloaded from the EU Publications Office in their consolidated
   versions and split along their own structure: article, annex, part, point. Tables keep their rows.
2. **Search.** PostgreSQL with pgvector finds candidates by meaning (multilingual E5) and by keywords
   (BM25 written in SQL, with a simple way to match inflected Polish words). A cross-encoder then
   sorts the best 30 again. All models run locally on a CPU.
3. **Agent.** A LangGraph graph lets a language model search, read neighbouring passages and submit
   an answer. A check step compares the quotes with the passages. A wrong quote goes back to the
   model, and after three rejected attempts the assistant says that it does not know.

The same search is available as a REST API and as an MCP server for assistants such as Claude.

## Results

How often the passage that answers the question is among the first results. Questions are in
everyday language. The `dev` half was used to choose the method, the `test` half only for this table.

| Search (22 `test` questions) | First | In top 3 | In top 6 |
|---|---|---|---|
| Keywords | 55% | 73% | 86% |
| Embeddings | 55% | 77% | 95% |
| Both merged | 55% | 86% | 100% |
| **Both merged, then sorted again** | **77%** | **100%** | **100%** |

On the `dev` half, the last step raised "in top 6" from 77% to 100%. It takes about 4 seconds per
search on a 16-thread processor. The set is small, so treat the numbers as a guide.

Answers to 25 `test` questions: 22 with an answer in the regulations and 3 without, which the
assistant has to refuse.

| Language model | Correct |
|---|---|
| Beam Contributor (free in the OpenCode Go plan) | 25 of 25 |
| DeepSeek V4.1 Flash | 25 of 25 |

- "Correct" means that the answer contains the expected fact. It does not catch false additions.
  Reading the answers found one from DeepSeek: after the correct limit for televisions (4 hours) it
  added a 20-minute limit from a regulation that does not cover them.
- With Beam, the first run gave 24 of 25: the agent ran out of steps before it could correct a
  rejected answer. That was fixed using the `dev` questions, and the test was then repeated.
  DeepSeek was measured before this fix.
- Results change a little between runs. A question uses about 15,000 to 25,000 input tokens.

All answers from Beam with their quotes are in [evals/answers.json](evals/answers.json).

## Run it

```
docker compose up --build
```

The first start downloads about 1 GB of models. Then open http://localhost:8080/docs. Search works
without any key. For answers, set `ECODESIGN_LLM_MODEL` and `ECODESIGN_LLM_API_KEY` (any API
compatible with OpenAI that supports tools; see `.env.example`).

Without Docker, on Windows with PostgreSQL 17 and Visual Studio:

```
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
scripts\build_pgvector.ps1
scripts\dev_db.ps1
.venv\Scripts\ecodesign index
.venv\Scripts\ecodesign search "limit poboru mocy telewizora w trybie czuwania"
.venv\Scripts\pytest
```

`ecodesign eval-search` and `ecodesign eval-answers` repeat the measurements, and `ecodesign-mcp`
starts the MCP server.

## Limits

- A checked quote proves that the text exists, not that the model understood it or that the rule
  applies to the product in the question.
- Formulas and drawings are images in the source, so the assistant only knows that they are there.
- The regulations are the versions listed in `src/ecodesign/acts.py`. New amendments have to be
  added by hand.
- This is not legal advice.

Texts of the regulations: © European Union, https://eur-lex.europa.eu. Only the versions published
in the Official Journal are authentic.
