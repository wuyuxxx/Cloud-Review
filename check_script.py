import pathlib, re

content = pathlib.Path("app/web/index.html").read_text("utf-8")
lines = content.split("\n")

# Extract the full script section
script_start = None
script_end = None
for i, line in enumerate(lines):
    if "<script>" in line and script_start is None:
        script_start = i
    if "</script>" in line and script_start is not None:
        script_end = i
        break

# Write the script section
for i in range(script_start, script_end+1):
    line = lines[i]
    # Clean non-ASCII for display
    clean = "".join(c if ord(c) < 128 else "?" for c in line)
    print(f"{i:>3}: {clean}")