import pathlib

content = pathlib.Path("app/web/index.html").read_text("utf-8")
lines = content.split("\n")

# Fix line 299 (0-indexed: 298): the err function has broken syntax
# Before: setTimeout(()=>el.style.opacity="0";setTimeout(function(){el.classList.add("hide")},200),6000)
# After:  setTimeout(function(){el.style.opacity="0";setTimeout(function(){el.classList.add("hide")},200)},6000)

for i, line in enumerate(lines):
    if i == 298:  # Line 299 (0-indexed)
        old = "setTimeout(()=>el.style.opacity='0';setTimeout(function(){el.classList.add('hide')},200),6000)"
        new = "setTimeout(function(){el.style.opacity='0';setTimeout(function(){el.classList.add('hide')},200)},6000)"
        if old in line:
            lines[i] = line.replace(old, new)
            print(f"Fixed line {i+1}: err function")
        else:
            print(f"WARNING: Could not find broken syntax on line {i+1}")
            print(f"  Line content: {line[:120]}")
        break

content = "\n".join(lines)
pathlib.Path("app/web/index.html").write_text(content, "utf-8")
print("Done")