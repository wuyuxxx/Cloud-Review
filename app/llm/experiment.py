"""实验检测模块 — 正则提取 + 文本窗口截取，不依赖 LLM 适配器。"""
import re
import logging

logger = logging.getLogger("uvicorn")

CHINESE_DIGITS = "一二三四五六七八九十"


def normalize_experiment_number(num: str) -> str:
    """统一实验编号格式：实验1 → 实验一, 实验2 → 实验二 ..."""
    if not num.startswith("实验"):
        return num
    digit_part = num[2:]
    # 如果后半部分已经是中文数字，直接返回
    if digit_part and all(c in CHINESE_DIGITS for c in digit_part):
        return num
    # 阿拉伯数字转中文
    try:
        d = int(digit_part)
        if 1 <= d <= 10:
            return f"实验{CHINESE_DIGITS[d - 1]}"
    except ValueError:
        pass
    return num


def regex_extract_experiments(text: str) -> list[str]:
    """正则提取实验编号。支持中文数字和阿拉伯数字。"""
    found: list[str] = []

    # 1. "实验"后紧跟着的单个中文字符
    chinese_nums = re.findall(rf"实验([{CHINESE_DIGITS}])", text)
    for d in chinese_nums:
        num = f"实验{d}"
        if num not in found:
            found.append(num)

    # 2. 数字格式：实验1、实验2 → 实验一、实验二（排除4位以上的实验室编号，用 (?!\d) 确保位数正确）
    digit_nums = re.findall(r"实验(\d{1,2})(?!\d)", text)
    for d in digit_nums:
        num = normalize_experiment_number(f"实验{d}")
        if num not in found:
            found.append(num)

    # 3. 带括号格式：实验（一）、实验(1)
    paren_cn = re.findall(rf"实验[（(]([{CHINESE_DIGITS}])[）)]", text)
    for d in paren_cn:
        num = f"实验{d}"
        if num not in found:
            found.append(num)
    paren_digit = re.findall(r"实验[（(](\d+)[）)]", text)
    for d in paren_digit:
        num = normalize_experiment_number(f"实验{d}")
        if num not in found:
            found.append(num)

    # 4. 带空格格式 — 中文：实验 一
    spaced_cn = re.findall(rf"实验[\s　]{{0,3}}([{CHINESE_DIGITS}])", text)
    for d in spaced_cn:
        num = f"实验{d}"
        if num not in found:
            found.append(num)
    # 带空格格式 — 数字：实验  1（排除 实验3408）
    spaced_digit = re.findall(r"实验[\s　]{0,3}(\d{1,2})(?!\d)", text)
    for d in spaced_digit:
        num = normalize_experiment_number(f"实验{d}")
        if num not in found:
            found.append(num)

    # 5. 章节编号格式：[一二三] / \d+ / \d+.\d+ 后跟实验/实验目的/实验内容（(?<!\d)\d{1,2}(?!\d)防止匹配"3408、实验"）
    for marker in [f"[{CHINESE_DIGITS}]", "(?<!\\d)\\d{1,2}(?!\\d)"]:
        chapter_patterns = [
            rf"({marker})[、．\.\s]+\s*(?:实验|实验目的|实验内容)",
            rf"(?:实验|实验目的|实验内容)\s*[：:：]?\s*({marker})",
        ]
        for pat in chapter_patterns:
            matches = re.findall(pat, text)
            for m in matches:
                if m.isdigit():
                    num = normalize_experiment_number(f"实验{m}")
                elif m in CHINESE_DIGITS:
                    num = f"实验{m}"
                else:
                    continue
                if num not in found:
                    found.append(num)

    return found


def extract_experiment_window(
    text: str, experiment_number: str, all_numbers: list[str]
) -> str:
    """从报告全文中截取指定实验的文本窗口。

    从该实验标题到下一个实验标题之间，返回前 15000 字符。
    """
    current_pos = text.find(experiment_number)
    if current_pos == -1:
        return text[:8000]

    # 找到下一个实验的起始位置
    next_pos = len(text)
    for en in all_numbers:
        if en == experiment_number:
            continue
        pos = text.find(en, current_pos + len(experiment_number))
        if pos != -1 and pos < next_pos:
            next_pos = pos

    start = max(0, current_pos - 500)
    end = min(len(text), next_pos + 1000)
    window = text[start:end]
    return window[:15000]
