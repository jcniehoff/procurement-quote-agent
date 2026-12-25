# procurement-quote-agent

Suppliers answer a purchase request with PDF quotes that all look different, and someone has to check each one by hand. This program reads a quote, compares it with the request, lists every deviation and lets a person decide.

## How it works

```mermaid
flowchart LR
    A[PDF quote] --> B["1 Get text<br/>(code)"] --> C["2 Extract items<br/>(LLM)"] --> D["3 Match items<br/>(code, then LLM)"] --> E["4 Check rules<br/>(code)"] --> F["5 Decide<br/>(person)"]
```

The order of the steps is fixed. The LLM only reads and matches; comparing and calculating is plain Python with `Decimal`, so every rule has a test. Items are matched by article number first, and the LLM is asked only about the rest. Doubtful matches are shown to the person instead of being guessed. Nothing is ever approved automatically.

It reports eight types of deviation: higher price (more than 2 %), different quantity, late delivery, missing item, unrequested item, extra cost, wrong total and missing information.

## Start

You need Python 3.12 or newer and a Claude API key. The program uses the model `claude-haiku-5-5`; checking one quote costs well under one US cent.

```bash
python -m pip install -r requirements.txt
export QUOTE_CHECKER_API_KEY=your-key      # PowerShell: $env:QUOTE_CHECKER_API_KEY = "your-key"
python -m quote_checker.cli check data/dev/quotes/dev-02.pdf
```

Decisions are logged in `out/decisions.jsonl`. Run the tests with `python -m pytest`; they need no key.

## Result

Measured with `python -m quote_checker.evaluate test` on 10 test quotes that were not used during development. They contain 12 built-in errors, and 2 quotes have none. An error counts as found only if quote, type and line are correct.

| Run | Found | Missed | False alarms |
|---|---|---|---|
| First run | 12 of 12 | 0 | 0 |

Nothing was changed after the first run, so it is also the final one.

## Where it fails

- **Invented data:** all companies, prices and quotes are generated, in three clean one-page layouts. Real quotes are messier.
- **Same origin:** test data and checker were both built with Claude Code, so the checker has only met errors it was designed for.
- **Small sample:** 12 of 12 still allows a true miss rate of up to about 22 % (95 % confidence), and it was a single run.
- **Scans:** a PDF without text is rejected with an error message.
- **Wrong but plausible answers:** if the LLM misreads a number or picks a wrong existing line, the code cannot notice it.
- **No ERP connection:** requests are JSON files, and the log does not record who decided.

Most of the code was written with Claude Code. I worked out the steps of the pipeline together with it, reviewed the code design, checked quotes by hand and wrote the late-delivery rule myself.
