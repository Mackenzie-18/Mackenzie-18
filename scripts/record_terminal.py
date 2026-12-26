"""Record real Null-Delusions sessions for the terminals on the profile and portfolio.

  GEMINI_API_KEY=... python scripts/record_terminal.py path/to/Null-Delusions

Runs the project's own chat function and writes docs/terminal.json. The key is read from the
environment, removed from it before any generated code runs, and never saved.
Needs: pip install fastapi google-genai
"""
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "terminal.json"
QUESTIONS = [
    "How many months contain the letter L?",
    "What is 987654321 * 123456789?",
    "How many Friday the 13ths are there in 2026?",
    "Which version of fastapi is installed?",
    "Write a function to reverse a string",
    "Who won the 2031 Cricket World Cup?",
]


def record(app, question):
    """Ask one question in a fresh chat and note what each stage of the server did."""
    steps, start = [], time.perf_counter()

    def note(kind, **more):
        steps.append({"kind": kind, "ms": round((time.perf_counter() - start) * 1000), **more})

    context, check, run = app.inject_runtime_context, app.verify_code_ast, app.run_python_verification

    def watch_context(message):
        out = context(message)
        note("context", added=len(out) - len(message))
        return out

    def watch_check(reply):
        blocks = len(app.PYTHON_FENCE_RE.findall(reply))
        note("reply", code=app.extract_python_code(reply) or "")
        ok, error = check(reply)
        note("check", ok=ok, blocks=blocks, error=error)
        return ok, error

    def watch_run(code):
        out = run(code)
        note("run", output=out)
        return out

    app.inject_runtime_context, app.verify_code_ast, app.run_python_verification = watch_context, watch_check, watch_run
    try:
        app.reset_chat()
        reply = app.send_message(app.ChatRequest(message=question))["reply"]
    finally:
        app.inject_runtime_context, app.verify_code_ast, app.run_python_verification = context, check, run
    note("answer")
    return {"question": question, "steps": steps, "reply": reply}


def main():
    key = os.environ.pop("GEMINI_API_KEY", "").strip()
    if not key or len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    import main as app
    app.load_api_key = lambda: key

    today = dt.date.today().isoformat()
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    done = {r["question"]: r for r in old.get("runs", [])} if old.get("recorded") == today else {}
    for question in QUESTIONS:
        if question in done:
            continue
        for attempt in range(3):
            try:
                done[question] = record(app, question)
                print("ok  ", question, flush=True)
                break
            except Exception as error:
                detail = str(getattr(error, "detail", error)).replace(key, "[key]")
                print("fail", question, "|", detail[:300], flush=True)
                if getattr(error, "status_code", 0) not in (429, 503):
                    break
                time.sleep(8)
        text = json.dumps({"recorded": today, "runs": [done[q] for q in QUESTIONS if q in done]}, ensure_ascii=False, indent=1)
        if key in text:
            sys.exit("The key turned up in the output, so nothing was saved.")
        if done:
            OUT.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"{len(done)} of {len(QUESTIONS)} recorded. Run it again today to fill any gaps.")


if __name__ == "__main__":
    main()
