import zipfile
import os
import re
import logging
from pathlib import Path
from docx import Document as DocxDocument

from app.core.models import Report, ImageBlock

logger = logging.getLogger("uvicorn")


def extract_any_archive(archive_path: str | Path, extract_dir: str | Path) -> list[Report]:
    """Extract a zip/7z/rar archive of reports. Returns Report objects."""
    archive_path = str(archive_path)
    extract_dir = Path(extract_dir)
    extract_dir.mkdir(parents=True, exist_ok=True)

    ext = os.path.splitext(archive_path)[1].lower()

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
    """完美修复 Windows 环境下 Zip 中文文件名乱码的问题"""
    with zipfile.ZipFile(path, "r") as zf:
        for entry in zf.infolist():
            # 修复核心：手动对文件名进行正确的编码转换
            try:
                # ZipFile 内部默认把非 UTF-8 的中文用 cp437 识别，这里给它逆向转回 gbk 或 utf-8
                filename = entry.filename.encode('cp437').decode('gbk')
            except Exception:
                try:
                    filename = entry.filename.encode('cp437').decode('utf-8')
                except Exception:
                    filename = entry.filename

            filename = filename.replace("\\", "/")
            if filename.startswith("/") or ".." in filename:
                continue

            # 将正确的文件名赋值回 entry 供 extract 使用
            entry.filename = filename
            zf.extract(entry, dest)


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

    for file_path in sorted(extract_dir.rglob("*")):
        if not file_path.is_file():
            continue

        ext = file_path.suffix.lower()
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


def _extract_docx(docx_path: str | Path, extract_dir: str | Path) -> tuple[str, list[ImageBlock]]:
    """Extract text + images from .docx."""
    docx_path = str(docx_path)
    img_out_dir = Path(extract_dir) / "images"
    img_out_dir.mkdir(parents=True, exist_ok=True)

    images: list[ImageBlock] = []
    doc = DocxDocument(docx_path)
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    full_text = "\n".join(paragraphs)

    with zipfile.ZipFile(docx_path, "r") as z:
        for name in z.namelist():
            if not (name.startswith("word/media/") or name.startswith("media/")):
                continue
            img_data = z.read(name)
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