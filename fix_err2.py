import pathlib

content = pathlib.Path("app/web/index.html").read_text("utf-8")

# Find the exact broken string and fix it
old = "setTimeout(()=>el.style.opacity='" + "'0'" + "';setTimeout(function(){el.classList.add('hide')},200),6000)"
new = "setTimeout(function(){el.style.opacity='" + "'0'" + "';setTimeout(function(){el.classList.add('hide')},200)},6000)"

if old in content:
    content = content.replace(old, new)
    print("Fixed err function syntax")
else:
    print("Trying alternate fix...")
    # Maybe the quotes are different
    old2 = "()=>el.style.opacity='" + "'0'" + "'"
    new2 = "function(){el.style.opacity='" + "'0'" + "'"
    if old2 in content:
        content = content.replace(old2, new2)
        print("Fixed via alternate approach")
    else:
        print(f"Could not find: {old2[:40]}")
        # Show the line containing err function
        for i, line in enumerate(content.split("\n")):
            if "err(msg)" in line:
                print(f"Line {i}: {line}")
                break

pathlib.Path("app/web/index.html").write_text(content, "utf-8")