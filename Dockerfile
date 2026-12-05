PDF & IMAGE DATA EXTRACTOR - UPDATED VERSION

This version fixes the requirements.txt formatting and adds position-aware PDF extraction for the supplied SOLAR MODULE DETAILS report layout. It extracts fields such as Report Date, Module Serial Number, Customer, Project, Module Manufacturer/Country/Manufactured In, Cell Manufacturer/Country/Manufactured In, Model, Certification Test Lab/Date, PMAX, IMP, VMP, FF, ISC, VOC and Tag ID.

TO UPDATE AN EXISTING GITHUB REPOSITORY:
1. Extract this ZIP on your computer.
2. Open your existing GitHub repository.
3. Replace app.py, requirements.txt, and templates/index.html with the files from this ZIP. Keep the templates folder structure.
4. Commit the changes. Render should automatically deploy.
5. Test with the same solar-module PDF and open View all fields in the results table. Export Excel to verify all fields.

IMPORTANT:
- The position-aware extraction is designed around the supplied SOLAR MODULE DETAILS PDF layout. Different report templates may need additional label/layout rules.
- OCR on scanned images can make mistakes; verify extracted values against the original document.
- This app has no login. Anyone with the public URL can use it. Do not upload confidential documents if public access is not acceptable.
- Uploaded temporary files are deleted after processing.
