import pathlib, re

html = pathlib.Path("app/web/index.html").read_text("utf-8")

# Remove ALL gsap references - use simple approach
# Find showHome function and replace its gsap calls
lines = html.split("\n")
new_lines = []
in_show_home = False
in_show_rating = False

for line in lines:
    # Skip individual gsap calls in showHome/showRating
    if 'gsap.to' in line or 'gsap.from' in line or 'gsap.fromTo' in line:
        # These were already partially replaced; skip the leftover gsap lines
        continue
    
    # Handle the showHome function - inject basic animation
    if 'function showHome(){' in line:
        new_lines.append(line)
        new_lines.append("  document.getElementById('ratingView').style.display='none';")
        new_lines.append("  document.getElementById('homeView').style.display='block';")
        new_lines.append("  document.getElementById('homeView').style.animation='fadeInUp 0.3s ease-out both';")
        new_lines.append("  document.querySelectorAll('.nav-link').forEach(function(l){l.classList.toggle('active',l.textContent.trim()==='首页')});")
        new_lines.append("  document.querySelectorAll('.mod-card').forEach(function(el,i){el.style.animation='fadeInUp 0.3s ease-out both';el.style.animationDelay=(i*0.04)+'s'});")
        continue
    
    if 'function showRating(){' in line:
        new_lines.append(line)
        new_lines.append("  document.getElementById('homeView').style.display='none';")
        new_lines.append("  document.getElementById('ratingView').style.display='block';")
        new_lines.append("  document.getElementById('ratingView').style.animation='fadeInUp 0.3s ease-out both';")
        new_lines.append("  document.querySelectorAll('.nav-link').forEach(function(l){l.classList.toggle('active',l.textContent.trim()==='报告评分')});")
        new_lines.append("  document.querySelectorAll('.card').forEach(function(el,i){el.style.animation='fadeInUp 0.2s ease-out both';el.style.animationDelay=(i*0.03)+'s'});")
        continue
    
    # Replace progress bar gsap animation
    line = line.replace('gsap.to($("progressFill"),{width:pct+"%",duration:.4,ease:"power2.out"})', 
                        ';document.getElementById("progressFill").style.width=pct+"%"')
    line = line.replace('gsap.to($(\'progressFill\'),{width:pct+\'%\',duration:.4,ease:\'power2.out\'})',
                        ';document.getElementById("progressFill").style.width=pct+"%"')
    
    # Replace any remaining references in the line (from context that already had gsap partially removed)  
    if 'document.getElementById(\"ratingView\").style.opacity' in line and '0.35s' in line:
        continue
    
    new_lines.append(line)

# Write back
output = "\n".join(new_lines)

# Also do blanket regex to catch any stragglers
output = re.sub(r'gsap\.[a-zA-Z]+\([^)]*\)', '', output)
output = re.sub(r'gsap\.[a-zA-Z]+\([^)]*\{[^}]*\}[^)]*\)', '', output)

pathlib.Path("app/web/index.html").write_text(output, "utf-8")

remaining = 'gsap' in output
print("GSAP removed:", not remaining)