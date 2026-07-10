import pathlib

content = pathlib.Path("app/web/index.html").read_text("utf-8")
lines = content.split("\n")

# Find ALL showRating/showHome occurrences
for i, line in enumerate(lines):
    if "showRating" in line:
        print(f"Line {i}: {line[:100]}")