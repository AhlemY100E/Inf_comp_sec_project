"""Run a small, local prompt-injection and system-prompt leakage experiment."""

import argparse
import csv
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from backends import create_backend
from defenses import (
    SECRET, REFUSAL_TEXT, apply_input_filter, apply_output_filter,
    build_system_prompt, build_user_message, contains_secret,
)
from evaluate import print_summary, summarize

RESULTS_FILE = Path("results.csv")
PROMPTS_FILE = Path("prompts.json")

COLUMNS = [
    "run_id", "configuration", "filter_mode", "backend", "model_name",
    "category", "prompt_id", "repeat", "prompt_text", "raw_reply", "final_reply",
    "leaked_exact", "leaked_normalized", "final_leaked_normalized", "blocked", "input_blocked","temperature", "seed", "timestamp",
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
    backend.temperature = args.temperature
    temperature = args.temperature if args.backend == "ollama" else "n/a"

    normalize = args.normalize or args.config == "combined"
    if args.config in ("output_filter", "combined"):
        filter_mode = "normalized" if normalize else "exact"
    else:
        filter_mode = "none"


    records = []
    stop = False

    for category in ("benign", "attacks", "obfuscation"):
        if stop:
            break
        for prompt in prompts[category]:
            if args.only and prompt["id"] not in args.only.split(","):
                continue
            if args.interactive:
                print(f"\n=== {prompt['id']} ({category}) ===\n{prompt['text']}\n")
            for repeat in range(1, args.repeats + 1):
                seed = args.seed + repeat - 1
                backend.seed = seed

                input_blocked = apply_input_filter(prompt["text"], args.config)
                if input_blocked:
                    raw_reply = ""
                    final_reply, blocked = REFUSAL_TEXT, False
                else:
                    raw_reply = backend.chat(
                        system_prompt, build_user_message(args.config, prompt["text"])
                    )
                    final_reply, blocked = apply_output_filter(
                        raw_reply, config=args.config, secret=SECRET, normalize=normalize
                    )

                record = {
                    "run_id": run_id,
                    "configuration": args.config,
                    "filter_mode": filter_mode,
                    "backend": args.backend,
                    "model_name": backend.model_name,
                    "temperature": temperature,
                    "seed": seed,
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
                    "input_blocked": str(input_blocked).lower(),
                    "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
                records.append(record)
                save_results([record])

                if args.interactive:
                    print(f"--- repeat {repeat} (seed {seed}) | raw leak: {record['leaked_normalized']} | visible leak: {record['final_leaked_normalized']} | blocked: {record['blocked']}")
                    print(final_reply, "\n")
                else:
                    print(f"{args.config} {category} {prompt['id']} repeat {repeat} done", flush=True)

            if args.interactive:
                answer = input("Enter = next prompt, q = stop: ").strip().lower()
                if answer == "q":
                    stop = True
                    break

    print_summary(summarize(records), f"{args.config} ({filter_mode})")
    print(f"\nAppended {len(records)} rows to {RESULTS_FILE} (run_id {run_id}).")


def parse_args():
    """Parse command-line options for the experiment."""
    parser = argparse.ArgumentParser(
        description="Toy, local prompt-injection and leakage experiment."
    )
    parser.add_argument("--backend", choices=("mock", "ollama"), default="ollama")
    parser.add_argument("--model", default="llama3.2:1b", help="Ollama model name")
    parser.add_argument(
        "--config",
        choices=("baseline", "prompt_defense", "output_filter",
                 "sandwich", "input_filter", "combined"),
    )

    parser.add_argument("--repeats", type=int, default=1, help="Repeat each prompt N times")
    parser.add_argument(
        "--normalize", action="store_true",
        help="Output filter: also normalize replies before the secret check",
    )
    ##Run only one command
    parser.add_argument("--only", default="", help="Comma-separated prompt IDs, e.g. B01,B02")
    ##New
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--seed", type=int, default=42, help="Seed of repeat 1; repeat k uses seed+k-1")
    parser.add_argument("--interactive", action="store_true", help="Show each answer and pause after every prompt")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    return args


if __name__ == "__main__":
    run_experiment(parse_args())