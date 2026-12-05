PUBLIC CLOUD DEPLOYMENT — PDF & IMAGE DATA EXTRACTOR

Deploy on Render:
1. Create/sign in to GitHub and create a repository named pdf-image-data-extractor.
2. Upload the CONTENTS of this folder to the repository.
3. Sign in at https://render.com/
4. Choose New + -> Blueprint and connect your GitHub repository.
5. Render detects render.yaml and builds the Docker service. Tesseract OCR is installed automatically.
6. When deployment finishes, open the public onrender.com URL.

No login is configured: anyone with the URL can use the application.
Do not upload confidential documents if public access is not acceptable.
The app deletes temporary uploaded files after processing. Results remain in the browser until cleared/refreshed.
Free hosting may sleep when idle; check Render's current limits and pricing.
OCR/pattern matching can make mistakes. Verify results against source documents.
