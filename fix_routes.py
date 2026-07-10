import sys

# Fix routes.py - wrap print to stderr with encoding-safe handling
with open("app/api/routes.py", "r", encoding="utf-8") as f:
    content = f.read()

old1 = '''import sys as _sys
        print(f"[routes] sending to LLM text(len={len(clean)}): {repr(clean[:150])}", file=_sys.stderr)'''
new1 = '''import sys as _sys
        try:
            print(f"[routes] sending to LLM text(len={len(clean)}): {repr(clean[:150])}", file=_sys.stderr)
        except UnicodeEncodeError:
            print(f"[routes] sending to LLM text(len={len(clean)})", file=_sys.stderr)'''

if old1 in content:
    content = content.replace(old1, new1)
    print("Fixed routes.py print 1")
else:
    print("WARNING: old1 not found!")
    print("Looking for:", repr(old1[:50]))

old2 = '''import sys as _sys
        print(f"[routes] LLM parse_rubric failed: {e}", file=_sys.stderr)'''
new2 = '''import sys as _sys
        try:
            print(f"[routes] LLM parse_rubric failed: {e}", file=_sys.stderr)
        except UnicodeEncodeError:
            print("[routes] LLM parse_rubric failed (encoding error)", file=_sys.stderr)'''

if old2 in content:
    content = content.replace(old2, new2)
    print("Fixed routes.py print 2")
else:
    print("WARNING: old2 not found!")

with open("app/api/routes.py", "w", encoding="utf-8") as f:
    f.write(content)

print("Done fixing routes.py")
