"""Đọc tệp bình luận tải lên web demo, giữ thứ tự và vị trí dòng nguồn."""

from io import BytesIO
import json
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from scripts.chuan_hoa_binh_luan_v2 import OUTPUT_HEADER, TEXT_HEADERS
from src.dataset.common import NS, normal, xlsx_row_cells, xlsx_shared_strings, xlsx_sheet_paths


MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_WORKBOOK_BYTES = 96 * 1024 * 1024
MAX_ROWS = 20_000
TEXT_FIELDS = (*TEXT_HEADERS, normal(OUTPUT_HEADER), "content", "text_original", "normalized", "body")
ID_FIELDS = ("comment_id", "id", "id bình luận")
MISSING = object()


def source_record(position, value, identifier=None):
    """Giữ ID dưới dạng chuỗi và đánh dấu các ô thiếu văn bản ở bước xử lý."""
    return {
        "row": position,
        "id": str(identifier) if type(identifier) in (str, int) and identifier != "" else None,
        "text": value if isinstance(value, str) else None,
    }


def json_rows(content, kind, fields):
    """Chấp nhận mảng câu, mảng đối tượng, tệp JSONL hoặc mảng comments/rows/data."""
    try:
        text = content.decode("utf-8-sig")
        if kind == "jsonl":
            entries = [(i, json.loads(line)) for i, line in enumerate(text.split("\n"), 1) if line.strip()]
        else:
            data = json.loads(text)
            if isinstance(data, dict):
                data = next((data[key] for key in ("comments", "rows", "data")
                             if isinstance(data.get(key), list)), [data])
            if not isinstance(data, list):
                raise ValueError("JSON cần chứa danh sách bình luận.")
            entries = enumerate(data, 1)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("Tệp JSON hoặc JSONL cần đúng cú pháp và mã hóa UTF-8.") from None

    rows = []
    found_field = False
    for number, entry in entries:
        identifier = None
        if isinstance(entry, dict):
            lookup = {normal(key): value for key, value in entry.items()}
            candidates = [lookup[name] for name in fields if name in lookup]
            value = next((text for text in candidates if isinstance(text, str) and text.strip()),
                         candidates[0] if candidates else MISSING)
            identifier = next((lookup[name] for name in ID_FIELDS if name in lookup), None)
        else:
            value = entry if isinstance(entry, str) else MISSING
        found_field |= value is not MISSING
        rows.append(source_record(number, value, identifier))
        if len(rows) > MAX_ROWS:
            raise ValueError(f"Tệp vượt giới hạn {MAX_ROWS:,} dòng bình luận.")
    if rows and not found_field:
        raise ValueError("Không tìm thấy trường bình luận trong JSON. Hãy nhập tên trường nếu dùng tên riêng.")
    return rows


def excel_rows(content, fields):
    """Tìm tiêu đề trong 12 dòng đầu, ưu tiên sheet Bình luận của workbook dự án."""
    try:
        with ZipFile(BytesIO(content)) as workbook:
            if sum(entry.file_size for entry in workbook.infolist()) > MAX_WORKBOOK_BYTES:
                raise ValueError("Nội dung Excel sau giải nén vượt 96 MB.")
            paths = xlsx_sheet_paths(workbook)
            strings = xlsx_shared_strings(workbook)
            for sheet in sorted(paths, key=lambda name: normal(name) != "bình luận"):
                path = paths[sheet]
                if not path.startswith("xl/worksheets/"):
                    continue
                tree = ET.fromstring(workbook.read(path))
                entries = iter(enumerate(tree.findall("s:sheetData/s:row", NS), 1))
                column = None
                for index, entry in entries:
                    if int(entry.get("r", index)) > 12:
                        break
                    headers = {normal(value): column for column, value in
                               xlsx_row_cells(entry, strings, skip_formulas=True).items() if value.strip()}
                    column = next((headers[name] for name in fields if name in headers), None)
                    if column is not None:
                        break
                if column is None:
                    continue
                id_column = next((headers[name] for name in ID_FIELDS if name in headers), None)
                rows = []
                for index, entry in entries:
                    cells = xlsx_row_cells(entry, strings, skip_formulas=True)
                    value = cells.get(column)
                    identifier = cells.get(id_column)
                    if value or identifier:
                        rows.append(source_record(int(entry.get("r", index)), value, identifier))
                    if len(rows) > MAX_ROWS:
                        raise ValueError(f"Tệp vượt giới hạn {MAX_ROWS:,} dòng bình luận.")
                return rows, sheet
    except (BadZipFile, ET.ParseError, IndexError, KeyError, OSError, RuntimeError, TypeError,
            AttributeError, NotImplementedError):
        raise ValueError("Không đọc được workbook Excel. Hãy chọn tệp .xlsx hợp lệ.") from None
    raise ValueError("Không tìm thấy cột bình luận. Hãy kiểm tra hàng tiêu đề hoặc nhập tên cột.")


def read_comments_file(content, kind, field):
    requested = normal(field)
    fields = (requested,) if requested else TEXT_FIELDS
    if kind == "xlsx":
        rows, sheet = excel_rows(content, fields)
    elif kind in {"json", "jsonl"}:
        rows, sheet = json_rows(content, kind, fields), None
    else:
        raise ValueError("Hãy chọn tệp .xlsx, .json hoặc .jsonl.")
    if not rows:
        raise ValueError("Tệp chưa có dòng bình luận để xử lý.")
    return rows, sheet
