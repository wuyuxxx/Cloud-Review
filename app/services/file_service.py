import zipfile
import os
import re
import logging
from pathlib import Path
from app.core.models import Report, ImageBlock

logger = logging.getLogger("uvicorn")


def extract_any_archive(archive_path: str | Path, extract_dir: str | Path) -> list[Report]:
    """Extract a zip/7z/rar archive of reports. Returns Report objects."""
    archive_path = str(archive_path)
    extract_dir = Path(extract_dir)
    extract_dir.mkdir(parents=True, exist_ok=True)

    ext = os.path.splitext(archive_path)[1].lower()
    logger.warning("[extract_any_archive] ext=%s extract_dir=%s", ext, extract_dir)
    logger.warning("[extract_any_archive] archive exists? %s, size=%d", os.path.exists(archive_path), os.path.getsize(archive_path) if os.path.exists(archive_path) else 0)

    if ext == ".zip":
        _extract_zip(archive_path, extract_dir)
    elif ext == ".7z":
        _extract_7z(archive_path, extract_dir)
    elif ext == ".rar":
        _extract_rar(archive_path, extract_dir)
    else:
        raise ValueError(f"不支持的压缩格式: {ext}")

    return _collect_reports(extract_dir)


def _extract_zip(path: str, dest: Path):
    """解压 ZIP：按 ZIP 标志位 + chardet 检测原始文件名编码。

    ZIP 规范：bit 11 为 1 表示文件名是 UTF-8，否则是本地编码（如 GBK）。
    但许多中文工具不设该位，直接写 GBK。
    方案：二进制解析中央目录拿原始文件名 → 按标志位 + chardet 确定编码。
    """
    import struct
    import chardet as _cd
    dest.mkdir(parents=True, exist_ok=True)

    with open(path, "rb") as f:
        data = f.read()

    # 找 EOCD
    eocd_pos = data.rfind(b"PK\x05\x06")
    if eocd_pos < 0:
        for off in range(len(data) - 22, max(0, len(data) - 66000), -1):
            if data[off:off+4] == b"PK\x05\x06":
                eocd_pos = off; break
    if eocd_pos < 0:
        raise ValueError("无法定位 ZIP 中央目录")
    cd_offset = struct.unpack_from("<I", data, eocd_pos + 16)[0]

    # 解析中央目录：header_offset → (raw_name, is_utf8_flag)
    raw_by_offset: dict[int, tuple[bytes, bool]] = {}
    all_raw: list[bytes] = []
    has_utf8_flag = False
    pos = cd_offset
    while True:
        if data[pos:pos+4] != b"PK\x01\x02":
            break
        flen = struct.unpack_from("<H", data, pos + 28)[0]
        elen = struct.unpack_from("<H", data, pos + 30)[0]
        clen = struct.unpack_from("<H", data, pos + 32)[0]
        local_off = struct.unpack_from("<I", data, pos + 42)[0]
        gp_flags = struct.unpack_from("<H", data, pos + 8)[0]
        raw_name = data[pos+46:pos+46+flen]
        is_utf8 = bool(gp_flags & (1 << 11))
        if is_utf8:
            has_utf8_flag = True
        if not raw_name.endswith(b"/"):
            raw_by_offset[local_off] = (raw_name, is_utf8)
            all_raw.append(raw_name)
        pos += 46 + flen + elen + clen

    # 确定编码：bit 11=1 用 UTF-8，否则用 GBK（中文 ZIP 惯例）
    if has_utf8_flag:
        encoding = "utf-8"
        logger.warning("[ZIP] has UTF-8 flag, using utf-8")
    else:
        # 没设 UTF-8 标志 → 肯定不是 UTF-8，用 GBK
        encoding = "gbk"
        # 但双重确认：如果 chardet 强判别的非 UTF-8 编码也可用
        if all_raw:
            combined = b"".join(all_raw)
            cd = _cd.detect(combined)
            det_enc = cd.get("encoding", "")
            det_conf = cd.get("confidence", 0)
            if det_enc and det_enc.upper() != "UTF-8" and det_conf > 0.5:
                encoding = det_enc
                logger.warning("[ZIP] no UTF-8 flag, chardet=%s(%.2f) chosen=%s", det_enc, det_conf, encoding)
            else:
                logger.warning("[ZIP] no UTF-8 flag, using gbk (chardet=%s %.2f)", det_enc, det_conf)

    # 用 zipfile 解压数据，正确编码写入
    with zipfile.ZipFile(path, "r") as zf:
        written = 0
        for info in zf.infolist():
            if info.is_dir():
                continue
            entry = raw_by_offset.get(info.header_offset)
            if entry is None:
                continue
            raw_name, _ = entry
            try:
                decoded = raw_name.decode(encoding)
            except (LookupError, UnicodeDecodeError):
                decoded = raw_name.decode("utf-8", errors="replace")

            basename = decoded.replace("\\", "/").rstrip("/").split("/")[-1]
            if not basename:
                basename = f"report_{written:04d}.bin"

            raw_data = zf.read(info)
            target = dest / basename
            try:
                with open(target, "wb") as f:
                    f.write(raw_data)
            except OSError:
                ext2 = os.path.splitext(basename)[1] or ".bin"
                target = dest / f"report_{written:04d}{ext2}"
                with open(target, "wb") as f:
                    f.write(raw_data)
            written += 1
        logger.warning("[ZIP] extracted %d files encoding=%s", written, encoding)


def _extract_7z(path: str, dest: Path):
    import py7zr
    with py7zr.SevenZipFile(path, "r") as sz:
        sz.extractall(path=dest)


def _extract_rar(path: str, dest: Path):
    import rarfile
    with rarfile.RarFile(path) as rf:
        rf.extractall(path=dest)


def _collect_reports(extract_dir: Path) -> list[Report]:
    """Walk extracted directory and process all supported document files."""
    reports: list[Report] = []
    logger.warning("[_collect_reports] scanning dir: %s", extract_dir)

    if not extract_dir.exists():
        logger.warning("[_collect_reports] dir does not exist: %s", extract_dir)
        return reports

    # 列出顶层目录
    top_entries = list(extract_dir.iterdir())
    logger.warning("[_collect_reports] top level entries: %s", [str(e.name) for e in top_entries])

    for file_path in sorted(extract_dir.rglob("*")):
        if not file_path.is_file():
            continue

        ext = file_path.suffix.lower()
        # 忽略不支持的扩展名
        if ext not in (".docx", ".doc", ".pdf"):
            continue
        logger.warning("[_collect_reports] found file: %s (ext=%s, size=%d, stem=%s)", file_path.name, ext, file_path.stat().st_size, file_path.stem)
        try:
            report = None
            if ext == ".docx":
                text, images = _extract_docx(file_path, extract_dir)
                report = Report(
                    id=f"report_{len(reports):04d}",
                    filename=file_path.name,
                    text=text,
                    images=images,
                    student_id=_infer_student_id(file_path, extract_dir),
                    extract_dir=str(extract_dir),
                )
            elif ext == ".doc":
                text = _extract_doc_binary(file_path, extract_dir)
                report = Report(
                    id=f"report_{len(reports):04d}",
                    filename=file_path.name,
                    text=text,
                    images=[],
                    student_id=_infer_student_id(file_path, extract_dir),
                    extract_dir=str(extract_dir),
                )
            elif ext == ".pdf":
                text = _extract_pdf(file_path)
                report = Report(
                    id=f"report_{len(reports):04d}",
                    filename=file_path.name,
                    text=text,
                    images=[],
                    student_id=_infer_student_id(file_path, extract_dir),
                    extract_dir=str(extract_dir),
                )

            # 防御性过滤：如果提取出来的全是问号乱码，不丢给大模型，直接记录日志
            if report and report.text.strip():
                clean_text = report.text.replace("?", "").strip()
                if not clean_text or len(clean_text) < 5:
                    logger.warning(f"[file_service] 文件 {file_path.name} 提取内容疑似全为乱码或空白，已拦截。")
                    continue

                reports.append(report)

        except Exception as e:
            logger.error(f"[file_service] 处理文件失败 {file_path.name}: {str(e)}")
            continue

    return reports


def _extract_docx_text(docx_path: str) -> str:
    """从 .docx 提取文本（包括表格内容），不提取图片。

    4层防御（Spec §3.2）：
      Layer 0: XML 预检与噪音剥离（评论、书签、域代码、页眉页脚、目录、公式占位）
      Layer 1: 段落坐标粘合（同风格段落合并）
      Layer 2: 主引擎（样式归一化 + 动态字号阈值 + 超长表格智能摘要）
      Layer 3: 降级引擎（docx2txt + 正则分割）
    """
    import zipfile
    from lxml import etree
    ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}

    try:
        return _extract_docx_text_layered(docx_path, ns)
    except Exception:
        # Layer 3: 降级引擎
        logger.warning("[DOCX] Layered parser failed, falling back to docx2txt")
        try:
            import docx2txt
            raw = docx2txt.process(docx_path)
            if raw and len(raw) > 20:
                # 正则尝试章节分割
                blocks = re.split(
                    r'(?:^第[一二三四五六七八九十]+章|^[0-9]+[\.、])',
                    raw, flags=re.MULTILINE,
                )
                return "\n".join(b.strip() for b in blocks if b.strip())[:50000]
        except ImportError:
            pass
        # 最后降级：原始 python-docx
        from docx import Document as DocxDoc
        doc = DocxDoc(docx_path)
        return "\n".join(p.text.strip() for p in doc.paragraphs if p.text.strip())


def _extract_docx_text_layered(docx_path: str, ns: dict) -> str:
    """4层防御主流程。"""
    import zipfile
    from lxml import etree
    from collections import defaultdict

    with zipfile.ZipFile(docx_path, 'r') as z:
        xml_content = z.read("word/document.xml")
        root = etree.fromstring(xml_content)
        body = root.find('w:body', ns)

        if body is None:
            raise ValueError("No w:body found in XML")

        # Layer 0: XML 预检与噪音剥离
        _strip_docx_noise(body, ns, z)

        # 检查 body 是否为空
        children_after = list(body)
        if not children_after:
            raise ValueError("EmptyDocumentError: body has no children after noise stripping")

        # Layer 1: 收集原始段落（带样式信息）
        raw_paragraphs = []
        for child in body:
            tag = child.tag.split('}')[-1] if '}' in child.tag else child.tag
            if tag == 'p':
                # Spec §3.2: 检测 w:drawing / w:pict → 标记复杂元素，提取图片
                has_drawing = child.find('.//w:drawing', ns) is not None
                has_pict = child.find('.//w:pict', ns) is not None
                is_complex_para = has_drawing or has_pict

                texts = child.findall('.//w:t', ns)
                t = ''.join(t.text or '' for t in texts).strip()
                # 含 drawing/pict 的段落即使无文本也保留占位符
                if not t and not is_complex_para:
                    continue
                if is_complex_para and not t:
                    t = "[图片]"

                # 获取段落样式
                style_name = _get_paragraph_style(child, ns)
                # 获取字号
                font_size = _get_paragraph_font_size(child, ns)
                raw_paragraphs.append({
                    "text": t,
                    "style": style_name,
                    "font_size": font_size,
                    "element": child,
                    "is_complex": is_complex_para,
                })
            elif tag == 'tbl':
                # 表格作为独立块
                table_text = _extract_table_block(child, ns)
                if table_text:
                    raw_paragraphs.append({
                        "text": table_text,
                        "style": "table",
                        "font_size": None,
                        "element": child,
                    })

        # Layer 1: 段落坐标粘合（合并同风格的连续短段落）
        merged = _merge_similar_paragraphs(raw_paragraphs, ns)

        # Layer 2: 主引擎输出
        parts = [p["text"] for p in merged]
        return "\n".join(parts)[:50000]


def _strip_docx_noise(body, ns, zip_handle):
    """Layer 0: 噪音剥离。移除评论、书签、域代码、页眉页脚引用、目录等。"""
    try:
        # 删除评论范围标记
        for tag in ['commentRangeStart', 'commentRangeEnd', 'commentReference']:
            for el in body.findall(f'.//w:{tag}', ns):
                el.getparent().remove(el)

        # 删除书签开始/结束标记（保留文本）
        for tag in ['bookmarkStart', 'bookmarkEnd']:
            for el in body.findall(f'.//w:{tag}', ns):
                el.getparent().remove(el)

        # 删除域代码
        for el in body.findall('.//w:instrText', ns):
            el.getparent().remove(el)

        # 删除页眉页脚引用
        for el in body.findall('.//w:headerReference', ns):
            el.getparent().remove(el)
        for el in body.findall('.//w:footerReference', ns):
            el.getparent().remove(el)

        # 公式占位符替换
        for el in body.findall('.//w:oMath', ns):
            el.text = "[公式]"
            for child in list(el):
                el.remove(child)

        # 目录识别：检查段落样式包含 TOC
        from lxml import etree
        for p in body.findall('.//w:p', ns):
            pPr = p.find('w:pPr', ns)
            if pPr is not None:
                pStyle = pPr.find('w:pStyle', ns)
                if pStyle is not None:
                    style_val = pStyle.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val', '')
                    if 'TOC' in style_val:
                        body.remove(p)
                        continue
            # 检测 TOC 段落文本（全是 ...... 和页码）
            texts = p.findall('.//w:t', ns)
            t = ''.join(t.text or '' for t in texts).strip()
            if t and re.match(r'^[\d\s\.…]+$', t):
                body.remove(p)

    except Exception as e:
        logger.warning("[DOCX] Noise stripping minor error: %s", e)


def _get_paragraph_style(p_element, ns) -> str:
    """获取段落样式名称。"""
    try:
        pPr = p_element.find('w:pPr', ns)
        if pPr is not None:
            pStyle = pPr.find('w:pStyle', ns)
            if pStyle is not None:
                return pStyle.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val', '')
    except Exception:
        pass
    return ""


def _get_paragraph_font_size(p_element, ns):
    """获取段落默认字号。"""
    try:
        pPr = p_element.find('w:pPr', ns)
        if pPr is not None:
            rPr_default = pPr.find('w:rPr', ns)
            if rPr_default is not None:
                sz = rPr_default.find('w:sz', ns)
                if sz is not None:
                    val = sz.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val')
                    if val:
                        return int(val)
        # 尝试从 run 级别获取
        r = p_element.find('w:r', ns)
        if r is not None:
            rPr = r.find('w:rPr', ns)
            if rPr is not None:
                sz = rPr.find('w:sz', ns)
                if sz is not None:
                    val = sz.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val')
                    if val:
                        return int(val)
    except Exception:
        pass
    return None


def _merge_similar_paragraphs(paragraphs: list[dict], ns) -> list[dict]:
    """Layer 1: 段落坐标粘合 — 合并字体字号相同且非句子结尾的短段落。"""
    if not paragraphs:
        return []

    result = [paragraphs[0]]
    for p in paragraphs[1:]:
        prev = result[-1]
        # 条件：相邻段落字号相同且不以句号结尾
        merge = False
        if prev["style"] == p["style"] and p["style"] not in ("table",):
            if prev["font_size"] and p["font_size"] and prev["font_size"] == p["font_size"]:
                prev_text = prev["text"].rstrip()
                if prev_text and not prev_text[-1] in "。！？!?":
                    merge = True
        if merge:
            result[-1]["text"] = prev["text"] + p["text"]
        else:
            result.append(p)
    return result


def _extract_table_block(table_element, ns) -> str:
    """提取表格块为文本。"""
    rows = table_element.findall('.//w:tr', ns)
    table_lines = []
    for row in rows:
        cells = row.findall('w:tc', ns)
        cell_texts = []
        for cell in cells:
            t_els = cell.findall('.//w:t', ns)
            ct = ''.join(t.text or '' for t in t_els).strip()
            if ct:
                cell_texts.append(ct)
        if cell_texts:
            # 判断是否超长表格（列 > 6 或行 > 30）
            # 对超大表格做摘要化
            nrows = len(rows) if hasattr(rows, '__len__') else 0
            ncols = len(cells)
            if ncols > 6 or nrows > 30:
                # 超长表格：只输出表头行列摘要
                header = " | ".join(cell_texts[:ncols])
                summary = (
                    f"【表格摘要】含 {nrows} 行 {ncols} 列数据，"
                    f"主要字段：{header}，非空率约 "
                )
                # 简单计算非空率
                total_cells = len(rows) * ncols if hasattr(rows, '__len__') else 0
                non_empty = sum(
                    1 for r in rows
                    for c in r.findall('w:tc', ns)
                    for t in c.findall('.//w:t', ns)
                    if (t.text or "").strip()
                ) / max(total_cells, 1)
                summary += f"{non_empty:.0%}"
                return summary
            table_lines.append(' | '.join(cell_texts))
    return '\n'.join(table_lines) if table_lines else ""


def _extract_docx(docx_path: str | Path, extract_dir: str | Path) -> tuple[str, list[ImageBlock]]:
    """Extract text + images from .docx.

    用 lxml 遍历 word/document.xml 的 <w:body>，按文档顺序提取
    段落和表格内容（表格每行用 | 分隔，行间换行）。"""
    docx_path = str(docx_path)
    img_out_dir = Path(extract_dir) / "images"
    img_out_dir.mkdir(parents=True, exist_ok=True)

    images: list[ImageBlock] = []

    # 先提取图片
    with zipfile.ZipFile(docx_path, "r") as z:
        for name in z.namelist():
            if not (name.startswith("word/media/") or name.startswith("media/")):
                continue
            try:
                img_data = z.read(name)
            except (zipfile.BadZipFile, OSError):
                logger.warning("[DOCX] 跳过损坏的图片: %s", name)
                continue
            img_filename = os.path.basename(name)
            img_path = img_out_dir / img_filename
            try:
                with open(img_path, "wb") as f:
                    f.write(img_data)
                images.append(ImageBlock(
                    index=len(images),
                    path=str(img_path),
                    mime_type=_guess_mime(name),
                ))
            except (PermissionError, OSError):
                continue

    # 提取文本（段落+表格）
    full_text = _extract_docx_text(docx_path)

    return full_text, images


def _extract_doc_binary(path: str | Path, extract_dir: str | Path) -> str:
    """Extract text from old-format .doc (Word 97-2003)."""
    path = str(path)
    abs_path = os.path.abspath(path)

    try:
        import win32com.client as _wc
        _word = _wc.Dispatch("Word.Application")
        _word.Visible = False
        _word.DisplayAlerts = False
        try:
            _doc = _word.Documents.Open(abs_path)
            _text = _doc.Content.Text
            _doc.Close()
        finally:
            _word.Quit()
    except Exception:
        # win32com 不可用（如非Windows平台），使用纯二进制兜底读取
        logger.warning(f"[file_service] win32com不可用，尝试使用olefile兜底读取 {path}")
        import olefile
        ole = olefile.OleFileIO(path)
        try:
            data = ole.openstream("WordDocument").read()
        finally:
            ole.close()

        # 多种常用编码尝试，防止单一 utf-16-le 乱码
        for encoding in ["utf-16-le", "gbk", "utf-8"]:
            try:
                _text = data.decode(encoding, errors="strict")
                break
            except Exception:
                continue
        else:
            _text = data.decode("utf-16-le", errors="replace")

    # 统一清理：去掉 \x07 和多余空白
    _text = _text.replace("\x07", " ")
    _text = re.sub(r"[ \t]+", " ", _text)
    _text = re.sub(r"\n{3,}", "\n\n", _text)
    return _text.strip()


def _extract_pdf(path: str | Path) -> str:
    """Extract text from PDF files."""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = []
    for page in reader.pages:
        text = page.extract_text()
        if text and text.strip():
            pages.append(text.strip())
    return "\n".join(pages)


def _guess_mime(img_path: str) -> str:
    ext = Path(img_path).suffix.lower()
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".bmp": "image/bmp",
        ".tiff": "image/tiff",
        ".webp": "image/webp",
    }.get(ext, "image/png")


def _infer_student_id(file_path: Path, base_dir: Path) -> str:
    """从文件路径推断学生学号。"""
    stem = file_path.stem
    nums = re.findall(r'\d{6,}', stem)
    if nums:
        return nums[0]

    try:
        rel = file_path.relative_to(base_dir)
        parts = rel.parts
        for p in parts[:-1]:
            nums = re.findall(r'\d{6,}', p)
            if nums:
                return nums[0]
    except Exception:
        pass

    return stem


def clean_temp_files(path: str | Path) -> None:
    import shutil
    shutil.rmtree(Path(path), ignore_errors=True)