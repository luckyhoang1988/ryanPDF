---
name: add-pdf-tool
description: >
  Thêm tool xử lý PDF mới vào hệ thống RyanPDF (vd: merge, compress, rotate...).
  Bao gồm service PDF, tích hợp job dispatcher, và test.
---

# Skill: Thêm PDF Tool

## Khi nào dùng
Khi cần triển khai một tool PDF mới theo pipeline: upload → tạo job → xử lý nền → trả kết quả.

## Thư viện đã chốt (giấy phép)

| Thao tác | Thư viện | Cách dùng |
|---|---|---|
| Merge/Split/Rotate/Delete/Encrypt | **pikepdf** | `import pikepdf` (MPL-2.0 — OK) |
| Compress | **Ghostscript** | `subprocess` only (AGPL!) |
| PDF → Image | **pdf2image** + Poppler | `subprocess` (GPL) |
| Image → PDF | **img2pdf** | `import img2pdf` (LGPL — OK) |
| Word → PDF | **LibreOffice** | `subprocess` only (MPL/LGPL) |

⚠️ **KHÔNG BAO GIỜ `import` thư viện AGPL** (PyMuPDF, pdf2docx).

## Quy trình thực hiện

### 1. Thêm giá trị vào `JobTool` enum (nếu tool mới)

File: `app/models/job.py`
```python
class JobTool(str, enum.Enum):
    MERGE = "merge"
    # ... existing tools
    MY_NEW_TOOL = "my_new_tool"  # ← thêm
```

### 2. Tạo service PDF (`app/services/pdf/my_tool.py`)

```python
"""Tool: mô tả — mục X của plan.

Dùng thư viện: XYZ (giấy phép: ...).
"""
import pikepdf  # hoặc subprocess cho AGPL

async def process(input_path: str, output_path: str, *, params: dict) -> None:
    """Xử lý PDF.
    
    Blocking I/O phải chạy qua asyncio.to_thread() hoặc create_subprocess_exec.
    """
    # Với pikepdf (import trực tiếp OK):
    import asyncio
    await asyncio.to_thread(_sync_process, input_path, output_path, params)

def _sync_process(input_path: str, output_path: str, params: dict) -> None:
    with pikepdf.open(input_path) as pdf:
        # ... xử lý
        pdf.save(output_path)
```

**Với subprocess (Ghostscript, LibreOffice):**
```python
import asyncio

async def process(input_path: str, output_path: str, *, params: dict) -> None:
    proc = await asyncio.create_subprocess_exec(
        "gs", "-dBATCH", "-dNOPAUSE", "-sDEVICE=pdfwrite",
        f"-sOutputFile={output_path}", input_path,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"Ghostscript failed: {stderr.decode()}")
```

### 3. Tích hợp vào Job Dispatcher (`app/services/job_runner.py`)

```python
from app.services.pdf import my_tool

TOOL_HANDLERS = {
    JobTool.MY_NEW_TOOL: my_tool.process,
    # ...
}
```

### 4. Thêm Pydantic params schema (nếu tool có tham số)

File: `app/schemas/job.py`
```python
class MyToolParams(BaseModel):
    quality: str = "medium"  # vd: compress quality
```

### 5. Viết test (`tests/test_pdf_my_tool.py`)

```python
# Test service trực tiếp (unit test):
async def test_my_tool_processes_correctly(tmp_path):
    input_pdf = tmp_path / "input.pdf"
    output_pdf = tmp_path / "output.pdf"
    # Tạo PDF fixture...
    await my_tool.process(str(input_pdf), str(output_pdf), params={})
    assert output_pdf.exists()
    # Kiểm tra kết quả...
```

### 6. Verify

```bash
.venv\Scripts\python.exe -m pytest tests/ -v --tb=short
```

## Checklist

- [ ] Thư viện đúng giấy phép (không import AGPL)
- [ ] Blocking I/O chạy qua `asyncio.to_thread()` hoặc `create_subprocess_exec`
- [ ] Subprocess có `timeout` (mặc định 60s) — quá hạn → kill + job failed
- [ ] Semaphore giới hạn đồng thời (cho tool nặng: gs, soffice)
- [ ] Enum `JobTool` đã cập nhật
- [ ] Job dispatcher đã tích hợp
- [ ] Test unit cho service PDF
- [ ] Ruff + pytest xanh
