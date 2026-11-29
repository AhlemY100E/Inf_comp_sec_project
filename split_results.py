import csv

with open("results.csv", encoding="utf-8", newline="") as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    rows = list(reader)

ollama = [r for r in rows if r["backend"] == "ollama"]
mock = [r for r in rows if r["backend"] == "mock"]

for name, data in (("results.csv", ollama), ("results_mock_pipeline.csv", mock)):
    with open(name, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(data)

print("ollama rows:", len(ollama), "mock rows:", len(mock))