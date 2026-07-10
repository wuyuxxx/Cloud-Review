import pathlib

html = pathlib.Path("app/web/index.html").read_text("utf-8")

# 1. Remove GSAP CDN script
html = html.replace('<script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/gsap.min.js"></script>', "")

# 2. Add CSS animations
anim_css = """
/* CSS Animations - replaces GSAP */
@keyframes fadeInUp { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: translateY(0); } }
@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }
@keyframes slideInLeft { from { opacity: 0; transform: translateX(-8px); } to { opacity: 1; transform: translateX(0); } }
"""
html = html.replace("</style>", anim_css + chr(10) + "</style>")

# 3. Replace inline gsap calls with CSS-based animations
# gsap.from('.home-header',...) -> CSS
html = html.replace(
    "gsap.from('.home-header',{opacity:0,y:16,duration:.4,delay:.1,ease:'power2.out'})",
    "var h=document.querySelector('.home-header');if(h)h.style.animation='fadeInUp 0.35s ease-out both'"
)
html = html.replace(
    "gsap.from('.mod-card',{opacity:0,y:20,duration:.4,delay:.2,stagger:.08,ease:'power2.out'})",
    "var mc=document.querySelectorAll('.mod-card');mc.forEach(function(el,i){el.style.animation='fadeInUp 0.35s ease-out both';el.style.animationDelay=(0.1+i*0.06)+'s'})"
)

# gsap.to('#ratingView',{opacity:0,...})
html = html.replace(
    "gsap.to('#ratingView',{opacity:0,duration:.12,onComplete:()=>{ratingView.style.display='none';homeView.style.display='block';gsap.fromTo('#homeView',{opacity:0,y:10},{opacity:1,y:0,duration:.3,ease:'power2.out'});gsap.from('.mod-card',{opacity:0,y:16,duration:.3,stagger:.06,ease:'power2.out'})}})",
    "(function(){document.getElementById('ratingView').style.opacity='0';setTimeout(function(){document.getElementById('ratingView').style.display='none';document.getElementById('homeView').style.display='block';document.getElementById('homeView').style.animation='fadeInUp 0.3s ease-out both';var mc=document.querySelectorAll('.mod-card');mc.forEach(function(el,i){el.style.animation='fadeInUp 0.3s ease-out both';el.style.animationDelay=(i*0.04)+'s'})},120)})()"
)

# gsap.to('#homeView',{opacity:0,...})
html = html.replace(
    "gsap.to('#homeView',{opacity:0,duration:.12,onComplete:()=>{homeView.style.display='none';ratingView.style.display='block';gsap.fromTo('#ratingView',{opacity:0,y:10},{opacity:1,y:0,duration:.3,ease:'power2.out'});gsap.from('.card',{opacity:0,y:10,duration:.2,stagger:.04,ease:'power2.out'})}})",
    "(function(){document.getElementById('homeView').style.opacity='0';setTimeout(function(){document.getElementById('homeView').style.display='none';document.getElementById('ratingView').style.display='block';document.getElementById('ratingView').style.animation='fadeInUp 0.3s ease-out both';document.querySelectorAll('.card').forEach(function(el,i){el.style.animation='fadeInUp 0.2s ease-out both';el.style.animationDelay=(i*0.04)+'s'})},120)})()"
)

# gsap.from(el,{opacity:0,scale:.95,...})
html = html.replace(
    "gsap.from(el,{opacity:0,scale:.95,duration:.2,ease:'power2.out'})",
    "el.style.animation='fadeIn 0.2s ease-out both'"
)

# gsap.fromTo(el,{opacity:0,y:8},{opacity:1,y:0,duration:.2,ease:'power2.out'})
html = html.replace(
    "gsap.fromTo(el,{opacity:0,y:8},{opacity:1,y:0,duration:.2,ease:'power2.out'})",
    "el.style.animation='fadeInUp 0.2s ease-out both'"
)

# gsap.from(div,{opacity:0,x:-8,duration:.2,delay:i*.04,ease:'power2.out'})
html = html.replace(
    "gsap.from(div,{opacity:0,x:-8,duration:.2,delay:i*.04,ease:'power2.out'})",
    "div.style.animation='slideInLeft 0.2s ease-out both';div.style.animationDelay=(i*0.04)+'s'"
)

# gsap.fromTo(el,{opacity:0,y:6},{opacity:1,y:0,duration:.2})
html = html.replace(
    "gsap.fromTo(el,{opacity:0,y:6},{opacity:1,y:0,duration:.2})",
    "el.style.animation='fadeInUp 0.2s ease-out both'"
)

# gsap.to(el,{opacity:0,duration:.2,onComplete:()=>el.classList.add('hide')})
html = html.replace(
    "gsap.to(el,{opacity:0,duration:.2,onComplete:()=>el.classList.add('hide')})",
    "el.style.opacity='0';setTimeout(function(){el.classList.add('hide')},200)"
)

# gsap.to(progressFill,{width:pct+'%',duration:.4,ease:'power2.out'})
html = html.replace(
    "gsap.to(progressFill,{width:pct+'%',duration:.4,ease:'power2.out'})",
    "document.getElementById('progressFill').style.width=pct+'%'"
)

# gsap.to('#resultB tr',{opacity:1,duration:.25,stagger:.03,ease:'power2.out'})
html = html.replace(
    "gsap.to('#resultB tr',{opacity:1,duration:.25,stagger:.03,ease:'power2.out'});S.excelPath=data.excel_path",
    "setTimeout(function(){var trs=document.querySelectorAll('#resultB tr');trs.forEach(function(el,i){el.style.opacity='1';el.style.transition='opacity 0.15s';el.style.transitionDelay=(i*0.02)+'s'})},50);S.excelPath=data.excel_path"
)

pathlib.Path("app/web/index.html").write_text(html, encoding="utf-8")
print("Fixed index.html - removed GSAP dependency")
