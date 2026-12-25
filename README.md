# procurement-quote-agent

Suppliers answer a purchase request with PDF quotes that all look different, and someone has to check each one by hand. This program reads a quote, compares it with the request, lists every deviation and lets a person decide. An optional agent looks into the deviations first and suggests what to do.

## How it works

```mermaid
flowchart LR
    A[PDF quote] --> B["1 Get text<br/>(code)"] --> C["2 Extract items<br/>(LLM)"] --> D["3 Match items<br/>(code, then LLM)"] --> E["4 Check rules<br/>(code)"] --> F["5 Decide<br/>(person)"]
    E -. "--agent" .-> G["Clarify deviations<br/>(agent)"] -.-> F
```

The order of steps 1 to 5 is fixed. The LLM only reads and matches; comparing and calculating is plain Python with `Decimal`, so every rule has a test. Items are matched by article number first, and the LLM is asked only about the rest. Doubtful matches are shown to the person instead of being guessed. Nothing is ever approved automatically.

It reports eight types of deviation: higher price (more than 2 %), different quantity, late delivery, missing item, unrequested item, extra cost, wrong total and missing information.

**The agent** starts after the check, because clarifying a deviation takes a different path each time. It chooses its own tools: read the quote, search past orders, compare other suppliers. It returns a recommendation and a mail draft. Code then looks for values the supplier cannot know, and a stronger model proofreads the draft. The agent has no tool to approve or send anything, and if it fails, the person decides without it.

## Start

You need Python 3.12 or newer and a Claude API key. Checking a quote uses `claude-haiku-5-5` and costs about 0.1 US cents. With `--agent` it is one to two cents, mostly for proofreading with `claude-sonnet-5-6`.

```bash
python -m pip install -r requirements.txt
export QUOTE_CHECKER_API_KEY=your-key      # PowerShell: $env:QUOTE_CHECKER_API_KEY = "your-key"
python -m quote_checker.cli check --agent data/dev/quotes/dev-02.pdf
```

Decisions are logged in `out/decisions.jsonl`. Run the tests with `python -m pytest`; they need no key.

## Result

Measured with `python -m quote_checker.evaluate test` on 10 test quotes that were not used during development. They contain 12 built-in errors, and 2 quotes have none. An error counts as found only if quote, type and line are correct.

| Run | Found | Missed | False alarms |
|---|---|---|---|
| First run | 12 of 12 | 0 | 0 |

Reading, matching and checking were not changed after the first run, so it is also the final one. The agent is not part of this measurement.

## Where it fails

- **Invented data:** all companies, prices and quotes are generated, in three clean one-page layouts. Real quotes are messier.
- **Same origin:** test data and checker were both built with Claude Code, so the checker has only met errors it was designed for.
- **Small sample:** 12 of 12 still allows a true miss rate of up to about 22 % (95 % confidence), and it was a single run.
- **Scans:** a PDF without text is rejected with an error message.
- **Wrong but plausible answers:** if the LLM misreads a number or picks a wrong existing line, the code cannot notice it.
- **The agent is not measured:** I only read samples. In development, drafts revealed our expected price, asked for an order confirmation although nothing was ordered, and invented a deadline. The mail checks now catch these cases, but a person still has to read every mail.
- **No ERP connection:** requests, past orders and supplier offers are JSON files, and the log does not record who decided.

Most of the code was written with Claude Code. I worked out the steps of the pipeline together with it, reviewed the code design, checked quotes by hand and wrote the late-delivery rule myself.
