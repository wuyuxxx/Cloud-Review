with open("app/services/scorer.py", "r", encoding="utf-8") as f:
    content = f.read()

# Find the _extract_table function and improve it
old_func = '''def _extract_table(text: str) -> list[Dimension]:
    """提取表格结构：序号\t考核内容\t分值\t得分

    匹配模式：每行中同时出现 数字 + 文本内容 + 分值(<=100)
    """
    dims = []
    lines = text.split("\\n")

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # 尝试 tab 分隔
        parts = [p.strip() for p in re.split(r'[\\t]+', line) if p.strip()]
        if len(parts) >= 3:
            try:
                num = int(parts[0])
                name = parts[1]
                score = int(parts[2])
                if 1 <= score <= 100 and 2 <= len(name) <= 60:
                    # 去掉序号前缀（如有）
                    name = re.sub(r'^\\d+[\u3001\u002e\\s]+', '', name)
                    dims.append(Dimension(name=name[:20], weight=score, criteria=line[:80]))
                    continue
            except ValueError:
                pass

        # 尝试空格/制表符分隔：只要 数字+文本+分值 在同一行
        m = re.search(r'(\\d+)\\s+[\\t ]+(.+?)\\s+[\\t ]+(\\d+)', line)
        if m:
            name = m.group(2).strip()
            score = int(m.group(3))
            if 1 <= score <= 100 and 2 <= len(name) <= 60:
                name = re.sub(r'^\\d+[\u3001\u002e\\s]+', '', name)
                dims.append(Dimension(name=name[:20], weight=score, criteria=line[:80]))

    return dims'''

new_func = '''def _extract_table(text: str) -> list[Dimension]:
    """提取表格结构：序号\\t考核内容\\t分值\\t得分 或 Markdown 管道符表格

    匹配模式：每行中同时出现 数字 + 文本内容 + 分值(<=100)
    """
    dims = []
    lines = text.split("\\n")

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # 去掉 Markdown 表格行首尾的管道符
        raw_line = line
        if line.startswith("|"):
            line = line.lstrip("|").strip()
        if line.endswith("|"):
            line = line.rstrip("|").strip()

        # 跳过表头分隔行（如 |---|----|）
        if re.match(r'^[\\s\\-:]++$', line.replace("|", "")):
            continue

        # 尝试 tab 分隔
        parts = [p.strip() for p in re.split(r'[\\t]+', raw_line) if p.strip()]
        if len(parts) >= 3:
            try:
                num = int(parts[0])
                name = parts[1]
                score = int(parts[2])
                if 1 <= score <= 100 and 2 <= len(name) <= 60:
                    name = re.sub(r'^\\d+[\u3001\u002e\\s]+', '', name)
                    dims.append(Dimension(name=name[:20], weight=score, criteria=raw_line[:80]))
                    continue
            except ValueError:
                pass

        # 尝试管道符/空格分隔
        # 先在管道符两边加空格，再按空格切分
        pipe_parts = [p.strip() for p in re.split(r'\\s*\\|\\s*', raw_line) if p.strip()]
        if len(pipe_parts) >= 3:
            try:
                num = int(pipe_parts[0])
                name = pipe_parts[1]
                score = int(pipe_parts[2])
                if 1 <= score <= 100 and 2 <= len(name) <= 60:
                    name = re.sub(r'^\\d+[\u3001\u002e\\s]+', '', name)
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
                name = re.sub(r'^\\d+[\u3001\u002e\\s]+', '', name)
                dims.append(Dimension(name=name[:20], weight=score, criteria=raw_line[:80]))

    return dims'''

if old_func in content:
    content = content.replace(old_func, new_func)
    print("Fixed _extract_table for pipe-delimited tables")
else:
    print("WARNING: old _extract_table not found!")
    # Debug: find what the function looks like in the file
    idx = content.find("def _extract_table")
    if idx >= 0:
        print("Found at position", idx)
        print(content[idx:idx+800])

with open("app/services/scorer.py", "w", encoding="utf-8") as f:
    f.write(content)

print("Done fixing scorer.py")
