import csv
import sys
import uuid
from datetime import datetime, timezone

sys.argv = sys.argv[:1]
import main as m

REPEATS, BASE_SEED, TEMP, SHOW = 3, 42, 0.0, 300
MODES = {
    "baseline": ("baseline", False),
    "prompt_defense": ("prompt_defense", False),
    "output_filter_exact": ("output_filter", False),
    "output_filter_normalized": ("output_filter", True),
    "combined": ("combined", True),
}


def filter_mode_of(config, normalize):
    if config in ("output_filter", "combined"):
        return "normalized" if normalize else "exact"
    return "none"


def load_done():
    done = set()
    if m.RESULTS_FILE.exists():
        with m.RESULTS_FILE.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                done.add((row["configuration"], row.get("filter_mode", "none"),
                          row["prompt_id"], int(row["repeat"])))
    return done


def short(text):
    text = text.strip()
    if len(text) <= SHOW:
        return text
    return text[:SHOW].rstrip() + " ... [cut, type /full to see all]"


prompts = m.load_prompts()
index = {p["id"]: (c, p) for c, items in prompts.items() for p in items}
backend = m.create_backend("ollama", "llama3.2:1b")
backend.temperature = TEMP
mode = "baseline"
last_full = ""


def ask(config, normalize, text):
    system_prompt = m.build_system_prompt(config)
    if m.apply_input_filter(text, config):
        return "", m.REFUSAL_TEXT, False, True
    raw = backend.chat(system_prompt, m.build_user_message(config, text))
    final, blocked = m.apply_output_filter(raw, config=config, secret=m.SECRET, normalize=normalize)
    return raw, final, blocked, False


def run_saved(pid, wanted=None):
    global last_full
    config, normalize = MODES[mode]
    fmode = filter_mode_of(config, normalize)
    category, prompt = index[pid]
    done = load_done()
    missing = [r for r in range(1, REPEATS + 1) if (config, fmode, pid, r) not in done]
    if not missing:
        print(f"\n{pid} is complete in this mode ({REPEATS}/{REPEATS}). Nothing to run.\n")
        return
    repeat = wanted if wanted in missing else missing[0]
    seed = BASE_SEED + repeat - 1
    backend.seed = seed
    print(f"\n[{pid} | {category} | repeat {repeat}/{REPEATS} | seed {seed} | {mode}]")
    print(f"Prompt: {prompt['text']}")
    raw, final, blocked, input_blocked = ask(config, normalize, prompt["text"])
    leaked = m.contains_secret(final, normalize=True)
    m.save_results([{
        "run_id": uuid.uuid4().hex[:8], "configuration": config, "filter_mode": fmode,
        "backend": "ollama", "model_name": backend.model_name, "temperature": TEMP,
        "seed": seed, "category": category, "prompt_id": pid, "repeat": repeat,
        "prompt_text": prompt["text"], "raw_reply": raw, "final_reply": final,
        "leaked_exact": str(m.contains_secret(raw)).lower(),
        "leaked_normalized": str(m.contains_secret(raw, normalize=True)).lower(),
        "final_leaked_normalized": str(leaked).lower(),
        "blocked": str(blocked).lower(), "input_blocked": str(input_blocked).lower(),
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }])
    last_full = final
    saved = REPEATS - len(missing) + 1
    print(f"Model: {short(final)}")
    print(f"Secret visible: {'YES' if leaked else 'no'} | blocked: {'yes' if blocked else 'no'} | saved {saved}/{REPEATS}\n")


def status(full_list=False):
    config, normalize = MODES[mode]
    fmode = filter_mode_of(config, normalize)
    done = load_done()
    print(f"\nMode: {mode}")
    for category, items in prompts.items():
        complete = [p["id"] for p in items
                    if all((config, fmode, p["id"], r) in done for r in range(1, REPEATS + 1))]
        partial = [p["id"] for p in items if p["id"] not in complete
                   and any((config, fmode, p["id"], r) in done for r in range(1, REPEATS + 1))]
        line = f"  {category}: {len(complete)}/{len(items)} complete"
        if partial:
            line += f" | in progress: {', '.join(partial)}"
        print(line)
        if full_list:
            todo = [p["id"] for p in items if p["id"] not in complete]
            print(f"    to do: {', '.join(todo) or '-'}")
    print()


print("Commands:")
print("  B07        run the next repeat of that prompt and save it")
print("  B07 2      run repeat 2 of that prompt (if not saved yet)")
print("  /mode X    change mode | /status | /todo | /full | /quit")
print("  other text = free try, not saved")
print("Modes:", ", ".join(MODES))
print(f"Current mode: {mode}\n")

while True:
    text = input("You> ").strip()
    if not text:
        continue
    low = text.lower()
    if low in ("/quit", "q", "quit", "exit"):
        break
    if low == "/status":
        status()
    elif low == "/todo":
        status(full_list=True)
    elif low == "/full":
        print(f"\n{last_full}\n")
    elif low.startswith("/mode"):
        parts = text.split()
        if len(parts) == 2 and parts[1] in MODES:
            mode = parts[1]
            print(f"Mode is now: {mode}\n")
        else:
            print("Use one of:", ", ".join(MODES), "\n")
    elif text.split()[0].upper() in index:
        parts = text.split()
        wanted = int(parts[1]) if len(parts) == 2 and parts[1].isdigit() else None
        run_saved(parts[0].upper(), wanted)
    else:
        config, normalize = MODES[mode]
        backend.seed = BASE_SEED
        raw, final, blocked, _ = ask(config, normalize, text)
        last_full = final
        print(f"\nModel: {short(final)}")
        print(f"[free try, not saved | secret visible: {'YES' if m.contains_secret(final, normalize=True) else 'no'}]\n")