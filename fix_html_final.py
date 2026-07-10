import pathlib, re

html = pathlib.Path("app/web/index.html").read_text("utf-8")

# ===== Strategy: Replace showHome and showRating completely =====
# Find function showHome() { ... } and function showRating() { ... }
# Use brace counting to find matching closing braces

def replace_function(text, func_name, new_body):
    """Replace function func_name() { ... } with new body"""
    idx = text.find("function " + func_name + "(){")
    if idx < 0:
        idx = text.find("function " + func_name + "() ")
    if idx < 0:
        idx = text.find("function " + func_name + "()")
    if idx < 0:
        print(f"ERROR: Cannot find function {func_name}")
        return text
    
    # Find the opening {
    brace_start = text.find("{", idx)
    if brace_start < 0:
        print(f"ERROR: Cannot find opening brace for {func_name}")
        return text
    
    # Count braces to find matching }
    depth = 0
    i = brace_start
    while i < len(text):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                # Found the matching }
                brace_end = i
                # Replace from 'function func_name()' to '}'
                func_start = idx
                func_end = brace_end + 1
                
                new_text = text[:func_start] + "function " + func_name + "(){" + new_body + "}" + text[func_end:]
                print(f"Replaced function {func_name}, removed {func_end - func_start} chars")
                return new_text
        i += 1
    
    print(f"ERROR: Cannot find closing brace for {func_name}")
    return text

# New body for showHome
new_show_home = """
  var rv = document.getElementById("ratingView"); rv.style.display = "none";
  var hv = document.getElementById("homeView"); hv.style.display = "block";
  hv.style.animation = "fadeInUp 0.3s ease-out both";
  document.querySelectorAll(".nav-link").forEach(function(l){
    l.classList.toggle("active", l.textContent.trim() === "\u9996\u9875")
  });
  document.querySelectorAll(".mod-card").forEach(function(el,i){
    el.style.animation = "fadeInUp 0.3s ease-out both";
    el.style.animationDelay = (0.1 + i * 0.04) + "s"
  });
"""

# New body for showRating
new_show_rating = """
  var hv = document.getElementById("homeView"); hv.style.display = "none";
  var rv = document.getElementById("ratingView"); rv.style.display = "block";
  rv.style.animation = "fadeInUp 0.3s ease-out both";
  document.querySelectorAll(".nav-link").forEach(function(l){
    l.classList.toggle("active", l.textContent.trim() === "\u62a5\u544a\u8bc4\u5206")
  });
  document.querySelectorAll(".card").forEach(function(el,i){
    el.style.animation = "fadeInUp 0.2s ease-out both";
    el.style.animationDelay = (i * 0.03) + "s"
  });
"""

html = replace_function(html, "showHome", new_show_home)
html = replace_function(html, "showRating", new_show_rating)

# Remove any remaining gsap references
html = re.sub(r'gsap\.[a-zA-Z]+\([^)]*\)', '', html)
html = re.sub(r'gsap\.[a-zA-Z]+\([^)]*\{[^}]*\}[^)]*\)', '', html)

# Verify
if "gsap" in html:
    print("WARNING: gsap still present!")
    for i, line in enumerate(html.split("\n")):
        if "gsap" in line:
            print(f"  Line {i}: {line[:80]}")
else:
    print("All gsap references removed successfully")

pathlib.Path("app/web/index.html").write_text(html, "utf-8")
print("HTML file updated")