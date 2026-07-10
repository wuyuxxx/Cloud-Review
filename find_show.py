import pathlib

content = pathlib.Path("app/web/index.html").read_text("utf-8")
lines = content.split("\n")

# Find ALL showRating/showHome occurrences
results = []
for i, line in enumerate(lines):
    if "showRating" in line or "showHome" in line:
        results.append(f"Line {i}: {line[:100]}")
    elif line.count("showRating") > 0 or line.count("showHome") > 0:
        results.append(f"Line {i}: {line[:100]}")

pathlib.Path("show_locs.txt").write_text("\n".join(results), "utf-8")
print(f"Found {len(results)} occurrences")