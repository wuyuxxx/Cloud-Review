import pathlib

content = pathlib.Path("app/web/index.html").read_text("utf-8")
lines = content.split("\n")

# Find script boundaries
script_start = None
script_end = None
for i, line in enumerate(lines):
    if "<script>" in line and script_start is None:
        script_start = i
    if "</script>" in line and script_start is not None:
        script_end = i
        break

print(f"Script section: lines {script_start}-{script_end}")

# Show all lines with showRating or showHome
for i in range(script_start, script_end):
    if "showRating" in lines[i] or "showHome" in lines[i]:
        print(f"  {i}: {lines[i].strip()[:120]}")