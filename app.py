import os, re, io, uuid
from pathlib import Path
from collections import defaultdict
from flask import Flask, render_template, request, send_file, jsonify
import fitz
import pytesseract
from PIL import Image
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 150 * 1024 * 1024
tmp = Path('/tmp/extractor_uploads')
tmp.mkdir(exist_ok=True)
allowed = {'.pdf', '.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp', '.webp'}

# Labels used on the solar-module report. Their positions are matched to
# the value printed to the right of each label on the same row.
LABELS = {
    'Report Date': ['report date'],
    'Module Serial Number': ['module serial no', 'module serial number', 'serial no', 'serial number'],
    'Customer': ['customer'],
    'Project': ['project'],
    'Manufacturer': ['manufacturer'],
    'Country': ['country'],
    'Manufactured In': ['manufactured in'],
    'Model': ['model'],
    'Certification Test Lab': ['cert test lab', 'certtest lab'],
    'Certification Test Date': ['cert test date', 'certtest date'],
    'Pmax (W)': ['pmaxw', 'pmax w', 'pmax'],
    'IMP (A)': ['impa', 'imp a', 'imp'],
    'VMP (V)': ['vmpv', 'vmp v', 'vmp'],
    'FF (%)': ['ff'],
    'ISC (A)': ['isca', 'isc a', 'isc'],
    'VOC (V)': ['vocv', 'voc v', 'voc'],
    'Tag ID': ['tag id'],
}

def norm_token(s):
    return re.sub(r'[^a-z0-9]', '', s.lower())

def ocr(im):
    return pytesseract.image_to_string(im.convert('RGB'), config='--oem 3 --psm 6')

def readfile(path, ext):
    if ext == '.pdf':
        doc = fitz.open(path)
        text = '\n'.join(page.get_text('text') for page in doc)
        if len(re.sub(r'\s+', '', text)) > 25:
            return text, 'PDF text', doc
        pages = []
        for page in doc:
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            pages.append(ocr(Image.open(io.BytesIO(pix.tobytes('png')))))
        return '\n'.join(pages), 'OCR', doc
    with Image.open(path) as im:
        return ocr(im), 'OCR', None

def pdf_layout_fields(doc):
    found = []
    seen = set()
    for page in doc:
        words = page.get_text('words')
        # Group words into visual rows using their vertical position.
        rows = []
        for word in sorted(words, key=lambda w: (w[1], w[0])):
            placed = False
            for row in rows:
                if abs(row['y'] - word[1]) <= 2.5:
                    row['words'].append(word)
                    placed = True
                    break
            if not placed:
                rows.append({'y': word[1], 'words': [word]})
        for row in rows:
            ws = sorted(row['words'], key=lambda w: w[0])
            toks = [norm_token(w[4]) for w in ws]
            matches = []
            for canonical, aliases in LABELS.items():
                for alias in aliases:
                    at = [norm_token(x) for x in alias.split()]
                    for i in range(len(toks) - len(at) + 1):
                        if toks[i:i+len(at)] == at:
                            matches.append((i, i + len(at), canonical))
            # Keep distinct label occurrences, including the repeated Module/Cell labels.
            matches.sort(key=lambda x: (x[0], x[1]))
            for j, (start, end, canonical) in enumerate(matches):
                stop = matches[j+1][0] if j+1 < len(matches) else len(ws)
                value_words = [w[4] for w in ws[end:stop] if norm_token(w[4]) not in {'', ':'}]
                # Skip punctuation-only tokens and any dangling colon.
                value = ' '.join(value_words).strip(' :;|')
                if not value:
                    continue
                key = (canonical, value)
                if key not in seen:
                    seen.add(key)
                    found.append({'field': canonical, 'value': value})
    # The same label appears in Module Details and Cell Details. Assign by known row position:
    # first occurrence is module detail, second occurrence is cell detail.
    for base, module_name, cell_name in [
        ('Manufacturer', 'Module Manufacturer', 'Cell Manufacturer'),
        ('Country', 'Module Country', 'Cell Country'),
        ('Manufactured In', 'Module Manufactured In', 'Cell Manufactured In'),
    ]:
        vals = [x['value'] for x in found if x['field'] == base]
        found = [x for x in found if x['field'] != base]
        if vals:
            found.append({'field': module_name, 'value': vals[0]})
        if len(vals) > 1:
            found.append({'field': cell_name, 'value': vals[1]})
    return found

def fields_from_text(text):
    out, seen = [], set()
    for line in text.replace('\r', '\n').splitlines():
        line = re.sub(r'\s+', ' ', line).strip()
        if ':' not in line:
            continue
        key, value = [x.strip(' :;|') for x in line.split(':', 1)]
        if not key or not value or len(key) > 65 or len(value) > 180:
            continue
        if not re.search(r'[A-Za-z]', key):
            continue
        sig = (key.casefold(), value.casefold())
        if sig not in seen:
            seen.add(sig)
            out.append({'field': key, 'value': value})
    return out

def special(fields, terms):
    for term in terms:
        for item in fields:
            if term in item['field'].casefold():
                return item['value']
    return 'Not found'

@app.get('/')
def home():
    return render_template('index.html')

@app.post('/extract')
def extract():
    uploads = request.files.getlist('files')
    if not uploads or all(not f.filename for f in uploads):
        return jsonify(error='Select files first'), 400
    results = []
    for f in uploads:
        if not f.filename:
            continue
        name = Path(f.filename).name
        ext = Path(name).suffix.lower()
        if ext not in allowed:
            results.append({'file_name': name, 'fields': [], 'method': 'Unsupported', 'pmax': '-', 'serial': '-', 'tag_id': '-', 'full_text': ''})
            continue
        path = tmp / (uuid.uuid4().hex + ext)
        f.save(path)
        doc = None
        try:
            text, method, doc = readfile(path, ext)
            fields = pdf_layout_fields(doc) if doc is not None and method == 'PDF text' else []
            # Add any readable label:value pairs not already captured by layout extraction.
            fallback = fields_from_text(text)
            existing = {(x['field'].casefold(), x['value'].casefold()) for x in fields}
            fields.extend(x for x in fallback if (x['field'].casefold(), x['value'].casefold()) not in existing)
            results.append({
                'file_name': name, 'fields': fields, 'method': method,
                'pmax': special(fields, ['pmax']),
                'serial': special(fields, ['module serial', 'serial no', 'serial number']),
                'tag_id': special(fields, ['tag id']), 'full_text': text
            })
        except Exception as exc:
            results.append({'file_name': name, 'fields': [], 'method': 'Error', 'pmax': '-', 'serial': str(exc)[:160], 'tag_id': '-', 'full_text': ''})
        finally:
            if doc is not None:
                doc.close()
            try:
                path.unlink()
            except OSError:
                pass
    return jsonify(results=results)

@app.post('/export')
def export():
    results = (request.get_json(silent=True) or {}).get('results', [])
    wb = Workbook()

    # Main sheet: one file per row, one extracted field per column.
    matrix = wb.active
    matrix.title = 'File-wise Matrix'
    field_names = []
    for result in results:
        for item in result.get('fields', []):
            field = str(item.get('field', '')).strip()
            if field and field not in field_names:
                field_names.append(field)
    headers = ['File Name'] + field_names + ['Extraction Method']
    matrix.append(headers)
    for cell in matrix[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='1F4E78')
    for result in results:
        values = {}
        for item in result.get('fields', []):
            field = str(item.get('field', '')).strip()
            if field and field not in values:
                values[field] = item.get('value', '')
        matrix.append([result.get('file_name', '')] +
                      [values.get(field, '') for field in field_names] +
                      [result.get('method', '')])
    matrix.freeze_panes = 'B2'
    matrix.auto_filter.ref = matrix.dimensions
    matrix.column_dimensions['A'].width = 42
    for col in range(2, len(headers) + 1):
        matrix.column_dimensions[get_column_letter(col)].width = 24

    # Detailed long-format sheet retained for traceability.
    detail = wb.create_sheet('All Extracted Fields')
    detail.append(['File Name', 'Field / Parameter', 'Extracted Value', 'Method'])
    for cell in detail[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='1F4E78')
    for result in results:
        for item in result.get('fields', []):
            detail.append([result.get('file_name', ''), item['field'], item['value'], result.get('method', '')])
    for i, width in enumerate([42, 32, 55, 18], 1):
        detail.column_dimensions[get_column_letter(i)].width = width
    detail.freeze_panes = 'A2'
    detail.auto_filter.ref = detail.dimensions

    key = wb.create_sheet('Key Fields')
    key.append(['File Name', 'Pmax', 'Module Serial Number', 'Tag ID', 'Method'])
    for cell in key[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='1F4E78')
    for result in results:
        key.append([result.get('file_name', ''), result.get('pmax', ''), result.get('serial', ''), result.get('tag_id', ''), result.get('method', '')])
    for i, width in enumerate([42, 20, 30, 32, 18], 1):
        key.column_dimensions[get_column_letter(i)].width = width

    raw = wb.create_sheet('Full Text')
    raw.append(['File Name', 'Extracted Text'])
    for result in results:
        raw.append([result.get('file_name', ''), result.get('full_text', '')])
    raw.column_dimensions['A'].width = 42
    raw.column_dimensions['B'].width = 110

    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    return send_file(stream, as_attachment=True, download_name='complete_extraction_results.xlsx', mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))
