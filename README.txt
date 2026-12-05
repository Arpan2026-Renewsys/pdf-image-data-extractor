
# PDF & Image Data Extractor

A local Flask web application that accepts multiple PDF/image files and extracts:
- File Name
- Pmax
- Module Serial Number

Results are displayed in a table and can be exported to Excel.

## Requirements
- Python 3.10 or newer
- Tesseract OCR installed on the computer (needed for scanned PDFs and images)

## Windows setup
1. Install Python 3.10+ and enable "Add Python to PATH".
2. Install Tesseract OCR for Windows. The installer is commonly distributed by the UB Mannheim project.
3. If Tesseract is not automatically detected, open `app.py` and uncomment/edit:
   `pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"`
4. Extract this ZIP to a folder.
5. Double-click `start_windows.bat`.
6. Open `http://127.0.0.1:5000` in your browser.

## Manual start
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

## Notes
- Uploads are processed on the machine running the server; temporary copies are deleted after extraction.
- The app uses embedded PDF text first and OCR when the PDF is scanned or has little extractable text.
- OCR accuracy depends on image quality, orientation, font size and scan clarity.
- Pmax and serial-number patterns may need adjustment for different report templates. Always verify extracted values against the source documents.
- The Flask development server is intended for local/office testing, not direct public-internet deployment.
