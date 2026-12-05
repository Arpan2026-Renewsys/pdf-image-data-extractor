import os, re, uuid, io
from pathlib import Path
from flask import Flask, render_template, request, send_file, jsonify
from werkzeug.utils import secure_filename
import fitz
from PIL import Image
import pytesseract
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

APP_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = APP_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
ALLOWED = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100 MB total request

# If Tesseract is installed but not on PATH, set its full path here, e.g.:
# pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

def normalize_text(s):
    return (s or "").replace("\u00a0", " ").replace("\r", "\n")

def extract_pdf_text(path):
    doc = fitz.open(path)
    chunks = []
    for page in doc:
        chunks.append(page.get_text("text"))
    return normalize_text("\n".join(chunks))

def ocr_image(image):
    # Improve legibility for common scanned inspection documents.
    image = image.convert("RGB")
    return pytesseract.image_to_string(image, config="--oem 3 --psm 6")

def get_document_text(path, ext):
    if ext == ".pdf":
        text = extract_pdf_text(path)
        if len(re.sub(r"\s+", "", text)) >= 25:
            return text, "PDF text"
        # Scanned PDF: OCR each page
        doc = fitz.open(path)
        pages = []
        for page in doc:
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            pages.append(ocr_image(img))
        return normalize_text("\n".join(pages)), "OCR"
    else:
        with Image.open(path) as img:
            return normalize_text(ocr_image(img)), "OCR"

def extract_pmax(text):
    # Accept labels such as Pmax, P-max, P max, Maximum Power and values in W.
    patterns = [
        r"(?i)\bP\s*[-_]?\s*max\b\s*[:=]?\s*([0-9]{2,4}(?:[.,][0-9]+)?)\s*(?:W|watt(?:s)?)?",
        r"(?i)\bmaximum\s+power\b\s*[:=]?\s*([0-9]{2,4}(?:[.,][0-9]+)?)\s*(?:W|watt(?:s)?)?"
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            return m.group(1).replace(",", ".") + (" W" if re.search(r"(?i)\b(?:W|watt)", m.group(0)) else "")
    # Some OCR output separates label and value onto adjacent lines.
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    for i, line in enumerate(lines):
        if re.search(r"(?i)\bP\s*[-_]?\s*max\b", line):
            candidate = re.search(r"([0-9]{2,4}(?:[.,][0-9]+)?)", line)
            if not candidate and i + 1 < len(lines):
                candidate = re.search(r"([0-9]{2,4}(?:[.,][0-9]+)?)", lines[i+1])
            if candidate:
                return candidate.group(1).replace(",", ".")
    return "Not found"

def extract_serial(text):
    # Prioritize long alphanumeric module identifiers, including R530... formats.
    patterns = [
        r"(?i)\bR\d{10,20}\b",
        r"(?i)\b(?:module\s*)?(?:serial\s*(?:no|number)?|s/?n)\s*[:#=\-]?\s*([A-Z0-9][A-Z0-9\-]{7,24})",
        r"(?i)\b[A-Z0-9]{12,22}\b"
    ]
    for idx, pat in enumerate(patterns):
        m = re.search(pat, text)
        if m:
            return m.group(1) if idx == 1 else m.group(0)
    return "Not found"

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/extract", methods=["POST"])
def extract():
    files = request.files.getlist("files")
    if not files or all(not f.filename for f in files):
        return jsonify({"error": "Please select at least one PDF or image."}), 400
    results = []
    for f in files:
        if not f.filename:
            continue
        original = Path(f.filename).name
        ext = Path(original).suffix.lower()
        if ext not in ALLOWED:
            results.append({"file_name": original, "pmax": "Unsupported file", "serial": "Unsupported file", "method": "-"})
            continue
        safe = secure_filename(Path(original).stem) or "document"
        saved = UPLOAD_DIR / f"{uuid.uuid4().hex}_{safe}{ext}"
        f.save(saved)
        try:
            text, method = get_document_text(saved, ext)
            results.append({
                "file_name": original,
                "pmax": extract_pmax(text),
                "serial": extract_serial(text),
                "method": method
            })
        except Exception as e:
            results.append({"file_name": original, "pmax": "Extraction error", "serial": str(e)[:120], "method": "-"})
        finally:
            try: saved.unlink()
            except OSError: pass
    return jsonify({"results": results})

@app.route("/export", methods=["POST"])
def export():
    data = request.get_json(silent=True) or {}
    rows = data.get("results", [])
    wb = Workbook()
    ws = wb.active
    ws.title = "Extraction Results"
    headers = ["File Name", "Pmax", "Module Serial Number", "Extraction Method"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(horizontal="center")
    for row in rows:
        ws.append([row.get("file_name", ""), row.get("pmax", ""), row.get("serial", ""), row.get("method", "")])
    widths = [48, 18, 30, 20]
    for i, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(output, as_attachment=True, download_name="extraction_results.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)