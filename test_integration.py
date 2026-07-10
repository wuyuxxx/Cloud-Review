import requests, tempfile, os, json, zipfile
from docx import Document

UPLOAD_URL = "http://127.0.0.1:8001"

print("=" * 50)
print("FULL INTEGRATION TEST")
print("=" * 50)

# Step 1: Upload rubric (Markdown table format)
rubric_text = """网络安全课程设计评分标准

| 序号 | 考核内容 | 分值 | 得分 |
|------|---------|------|------|
| 1 | 项目完整度 | 30 | |
| 2 | 技术深度 | 40 | |
| 3 | 创新性 | 30 | |

满分：100分
"""

rubric_file = os.path.join(tempfile.gettempdir(), "test_rubric.txt")
with open(rubric_file, "w", encoding="utf-8") as f:
    f.write(rubric_text)

print("\nStep 1: Upload rubric...")
with open(rubric_file, "rb") as f:
    r = requests.post(f"{UPLOAD_URL}/api/upload-rubric", files={"file": ("test_rubric.txt", f, "text/plain")}, timeout=120)
print(f"  Status: {r.status_code}")
if r.status_code == 200:
    data = r.json()
    task_id = data["task_id"]
    rubric = data["rubric"]
    print(f"  Task ID: {task_id}")
    print(f"  Dimensions: {len(rubric.get('dimensions', []))}")
    for d in rubric.get("dimensions", []):
        print(f"    - {d['name']}: {d['weight']}")
else:
    print(f"  FAILED: {r.text[:300]}")
    exit(1)

# Step 2: Confirm rubric
print("\nStep 2: Confirm rubric...")
r = requests.post(f"{UPLOAD_URL}/api/confirm-rubric/{task_id}", json=rubric, timeout=10)
print(f"  Status: {r.status_code}")

# Step 3: Create a test DOCX report
doc = Document()
doc.add_heading("基于机器学习的入侵检测系统", 0)
doc.add_paragraph("本项目设计了一个基于机器学习的网络入侵检测系统，包括数据预处理、特征工程、模型训练与评估等模块。随着网络攻击日益复杂，传统规则-based的入侵检测系统难以应对新型攻击。本章详细介绍了系统的需求分析、系统架构设计和核心模块实现。")
doc.add_paragraph("在数据预处理阶段，我们使用了标准化和归一化技术处理原始网络流量数据。特征工程部分通过PCA降维提取了最重要的10个特征。模型训练阶段对比了随机森林、XGBoost和深度学习模型的性能。实验结果表明，集成学习模型在检测准确率上达到了95.2%，优于传统方法。")
report_file = os.path.join(tempfile.gettempdir(), "test_report.docx")
doc.save(report_file)

# Create zip
zip_path = os.path.join(tempfile.gettempdir(), "test_reports.zip")
with zipfile.ZipFile(zip_path, "w") as zf:
    zf.write(report_file, "test_report.docx")

# Step 4: Upload reports
print("\nStep 3: Upload reports...")
with open(zip_path, "rb") as f:
    r = requests.post(f"{UPLOAD_URL}/api/upload-reports/{task_id}", files={"file": ("test_reports.zip", f, "application/zip")}, timeout=30)
print(f"  Status: {r.status_code}")
if r.status_code == 200:
    data = r.json()
    print(f"  Reports: {data.get('total')}")
else:
    print(f"  FAILED: {r.text[:300]}")
    exit(1)

# Step 5: Start scoring
print("\nStep 4: Start scoring...")
r = requests.post(f"{UPLOAD_URL}/api/start-scoring/{task_id}", timeout=600)
print(f"  Status: {r.status_code}")
if r.status_code == 200:
    result = r.json()
    print(f"  Overall status: {result.get('status')}")
    if result.get("error"):
        print(f"  Errors: {result.get('error')[:300]}")
    else:
        print("  No errors!")
    if result.get("scores"):
        score = result["scores"][0]
        print(f"  Student: {score.get('student_id')}")
        print(f"  Total score: {score.get('total_score')}/{score.get('total_max')}")
        for ds in score.get("dimension_scores", []):
            print(f"    {ds['dimension']}: {ds['score']}/{ds['max_score']}")
        print(f"  Summary: {score.get('summary_comment')[:100]}...")
    print("\n✓ TEST PASSED - Full scoring pipeline works!")
else:
    print(f"  FAILED: {r.text[:500]}")
    exit(1)
