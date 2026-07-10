# fix_scorer_extract.py
with open("app/services/scorer.py", "r", encoding="utf-8") as f:
    lines = f.readlines()

# Find the _extract_table function boundaries
func_start = None
func_end = None
for i, line in enumerate(lines):
    if line.strip().startswith("def _extract_table"):
        func_start = i
    elif func_start is not None and line.strip().startswith("def ") and i > func_start:
        func_end = i
        break
if func_end is None:
    func_end = len(lines)

print(f"_extract_table: lines {func_start} to {func_end}")

# Read the old function
old_func_text = "".join(lines[func_start:func_end])

new_func = '''def _extract_table(text: str) -> list[Dimension]:
    """提取表格结构：序号\t考核内容\t分值\t得分 或 Markdown 管道符表格

    匹配模式：每行中同时出现 数字 + 文本内容 + 分值(<=100)
    """
    dims = []
    lines = text.split("\\n")

    for line in lines:
        raw_line = line.strip()
        if not raw_line:
            continue

        # 去掉 Markdown 表格行首尾的管道符
        line = raw_line.lstrip("|").strip().rstrip("|").strip()

        # 跳过表头分隔行（如 |---|----|）
        if re.match(r'^[\\s\\-:]+$', line):
            continue

        # 尝试 tab 分隔
        parts = [p.strip() for p in re.split(r'[\\t]+', raw_line) if p.strip()]
        if len(parts) >= 3:
            try:
                num = int(parts[0])
                name = parts[1]
                score = int(parts[2])
                if 1 <= score <= 100 and 2 <= len(name) <= 60:
                    # 去掉序号前缀（如有）
                    name = re.sub(r'^\\d+[\u3001．.\\s]+', '', name)
                    dims.append(Dimension(name=name[:20], weight=score, criteria=raw_line[:80]))
                    continue
            except ValueError:
                pass

        # 尝试管道符分隔
        pipe_parts = [p.strip() for p in re.split(r'\\s*\\|\\s*', raw_line) if p.strip()]
        if len(pipe_parts) >= 3:
            try:
                num = int(pipe_parts[0])
                name = pipe_parts[1]
                score = int(pipe_parts[2])
                if 1 <= score <= 100 and 2 <= len(name) <= 60:
                    name = re.sub(r'^\\d+[\u3001．.\\s]+', '', name)
                    dims.append(Dimension(name=name[:20], weight=score, criteria=raw_line[:80]))
                    continue
            except ValueError:
                pass

        # 尝试空格/制表符分隔：只要 数字+文本+分值 在同一行
        m = re.search(r'(\\d+)\\s+[\\t ]+(.+?)\\s+[\\t ]+(\\d+)', raw_line)
        if m:
            name = m.group(2).strip()
            score = int(m.group(3))
            if 1 <= score <= 100 and 2 <= len(name) <= 60:
                name = re.sub(r'^\\d+[\u3001．.\\s]+', '', name)
                dims.append(Dimension(name=name[:20], weight=score, criteria=raw_line[:80]))

    return dims

'''

# Replace the function
new_lines = lines[:func_start] + [new_func] + lines[func_end:]

with open("app/services/scorer.py", "w", encoding="utf-8") as f:
    f.writelines(new_lines)

print("Fixed _extract_table with pipe-delimited support")

# Verify
import ast
with open("app/services/scorer.py", "r", encoding="utf-8") as f:
    ast.parse(f.read())
print("Syntax OK")
