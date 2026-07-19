"""同批查重 — 基于文本相似度检测"""
import hashlib, re


def compute_text_hash(text: str) -> str:
    """计算文本的 SHA256 哈希（用于快速去重）。"""
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def jaccard_similarity(text_a: str, text_b: str) -> float:
    """基于 Jaccard 相似度的文本比较。
    将文本按 2-gram 切分为词集合，计算交集/并集。
    """
    def shingle(t, n=2):
        """n-gram 分片"""
        chars = re.sub(r'[\s,，。.．、；;：:！!?？()（）\[\]【】""''\n\r\t]+', '', t)
        return set(chars[i:i+n] for i in range(len(chars)-n+1))
    set_a = shingle(text_a)
    set_b = shingle(text_b)
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def find_similar_pairs(reports_with_text: list[tuple]) -> list[dict]:
    """在报告列表中查找相似对。
    reports_with_text: [(report_id, student_id, text), ...]
    返回: [{report_a_id, report_b_id, student_a, student_b, similarity}, ...]
    """
    results = []
    n = len(reports_with_text)
    # 先按 hash 分组做快速去重
    hash_groups: dict[str, list] = {}
    for rid, sid, text in reports_with_text:
        h = compute_text_hash(text)
        hash_groups.setdefault(h, []).append((rid, sid))

    # 完全相同的 hash — 100% 相似
    for h, items in hash_groups.items():
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                results.append({
                    "report_a_id": items[i][0], "report_b_id": items[j][0],
                    "student_a": items[i][1], "student_b": items[j][1],
                    "similarity": 1.0,
                })

    # Jaccard 比较不同 hash 的分组（取前 50 个 token 做抽样加速）
    texts_by_hash = {}
    for rid, sid, text in reports_with_text:
        h = compute_text_hash(text)
        if h not in texts_by_hash:
            texts_by_hash[h] = (rid, sid, text)

    hash_list = list(texts_by_hash.values())
    for i in range(len(hash_list)):
        for j in range(i + 1, len(hash_list)):
            sim = jaccard_similarity(hash_list[i][2], hash_list[j][2])
            if sim >= 0.5:  # 阈值
                results.append({
                    "report_a_id": hash_list[i][0], "report_b_id": hash_list[j][0],
                    "student_a": hash_list[i][1], "student_b": hash_list[j][1],
                    "similarity": round(sim, 4),
                })
    return results
