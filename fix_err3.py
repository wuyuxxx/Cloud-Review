import pathlib

content = pathlib.Path("app/web/index.html").read_text("utf-8")

# The broken line: setTimeout(()=>el.style.opacity='0';setTimeout(function(){el.classList.add('hide')},200),6000)
# The fix:       setTimeout(function(){el.style.opacity='0';setTimeout(function(){el.classList.add('hide')},200)},6000)

old = "setTimeout(()=>el.style.opacity=" + "'0'" + ";setTimeout(function(){el.classList.add('hide')},200),6000)"
new = "setTimeout(function(){el.style.opacity=" + "'0'" + ";setTimeout(function(){el.classList.add('hide')},200)},6000)"

if old in content:
    content = content.replace(old, new)
    print("Fixed!")
else:
    print("NOT FOUND. Searching for part of it...")
    # Try to find just the problem part
    for i, line in enumerate(content.split("\n")):
        if "el.style.opacity" in line and "setTimeout" in line:
            print(f"Line {i}: {line[:200]}")