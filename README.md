# SourceCheck — Lab 08

**Student:** Yasmin Ahmed Radwan  
**ID:** 231000650

SourceCheck reviews fictional lab notices and produces an evidence-backed submission checklist. The Analyst extracts a draft, the Reviewer checks for explicit replacements or conflicts, and the Supervisor decides whether the draft needs one revision.

## Architecture

![SourceCheck architecture showing the Analyst, Reviewer, Supervisor, revision loop, and SQLite checkpointer](architecture.png)

LangGraph saves the shared state, including the draft, review feedback, and revision count, in SQLite under a thread ID.

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python sourcecheck.py --thread demo
python sourcecheck.py --thread demo --resume
```

Use a new thread name for each fresh run. Use the same thread name with `--resume` to read a saved result.

## Demo result

Notice A asks for a ZIP file by December 20. Notice B explicitly replaces A and asks for a GitHub repository link by December 22. The Reviewer flags the outdated draft and the Supervisor routes it back for revision. The final checklist cites Notice B.

See [run_log.txt](run_log.txt) for the terminal evidence. The specialists use deterministic rules designed for the sample notice format.
