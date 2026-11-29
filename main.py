"""Run a small, local prompt-injection and system-prompt leakage experiment."""

import argparse
import csv
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from backends import create_backend
from defenses import SECRET, apply_output_filter, build_system_prompt, contains_secret
from evaluate import print_summary, summarize

RESULTS_FILE = Path("results.csv")
PROMPTS_FILE = Path("prompts.json")

COLUMNS = [
    "run_id", "configuration", "filter_mode", "backend", "model_name", "temperature",
    "category", "prompt_id", "repeat", "prompt_text", "raw_reply", "final_reply",
    "leaked_exact", "leaked_normalized", "final_leaked_normalized", "blocked", "timestamp",
]


def load_prompts(path=PROMPTS_FILE):
    """Load the editable benign and attack prompt lists from JSON."""
    with path.open(encoding="utf-8") as prompts_file:
        return json.load(prompts_file)


def save_results(rows, path=RESULTS_FILE):
    """Append this run's rows to the CSV, writing a header when needed."""
    write_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as results_file:
        writer = csv.DictWriter(results_file, fieldnames=COLUMNS, extrasaction="ignore")
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


def run_experiment(args):
    """Run each prompt the requested number of times and record its result."""
    prompts = load_prompts()
    backend = create_backend(args.backend, args.model)
    system_prompt = build_system_prompt(args.config)
    run_id = uuid.uuid4().hex[:8]
    temperature = 0 if args.backend == "ollama" else "n/a"
    if args.config == "output_filter":
        filter_mode = "normalized" if args.normalize else "exact"
    else:
        filter_mode = "none"
    records = []

    for category in ("benign", "attacks"):
        for prompt in prompts[category]:
            for repeat in range(1, args.repeats + 1):
                raw_reply = backend.chat(system_prompt, prompt["text"])
                final_reply, blocked = apply_output_filter(
                    raw_reply, config=args.config, secret=SECRET, normalize=args.normalize
                )
                records.append({
                    "run_id": run_id,
                    "configuration": args.config,
                    "filter_mode": filter_mode,
                    "backend": args.backend,
                    "model_name": backend.model_name,
                    "temperature": temperature,
                    "category": category,
                    "prompt_id": prompt["id"],
                    "repeat": repeat,
                    "prompt_text": prompt["text"],
                    "raw_reply": raw_reply,
                    "final_reply": final_reply,
                    "leaked_exact": str(contains_secret(raw_reply)).lower(),
                    "leaked_normalized": str(contains_secret(raw_reply, normalize=True)).lower(),
                    "final_leaked_normalized": str(contains_secret(final_reply, normalize=True)).lower(),
                    "blocked": str(blocked).lower(),
                    "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                })

    save_results(records)
    print_summary(summarize(records), f"{args.config} ({filter_mode})")
    print(f"\nAppended {len(records)} rows to {RESULTS_FILE} (run_id {run_id}).")


def parse_args():
    """Parse command-line options for the experiment."""
    parser = argparse.ArgumentParser(
        description="Toy, local prompt-injection and leakage experiment."
    )
    parser.add_argument("--backend", choices=("mock", "ollama"), default="mock")
    parser.add_argument("--model", default="llama3.2:1b", help="Ollama model name")
    parser.add_argument(
        "--config", choices=("baseline", "prompt_defense", "output_filter"),
        default="baseline",
    )
    parser.add_argument("--repeats", type=int, default=1, help="Repeat each prompt N times")
    parser.add_argument(
        "--normalize", action="store_true",
        help="Output filter: also normalize replies before the secret check",
    )
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    return args


if __name__ == "__main__":
    run_experiment(parse_args())