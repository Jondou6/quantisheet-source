QuantiSheet's built-in OCR language data
=========================================

eng.traineddata - English, from the Tesseract OCR project's tessdata_fast
repository (https://github.com/tesseract-ocr/tessdata_fast), the same file
Debian and Ubuntu ship in tesseract-ocr-eng.
SHA-256 7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2

Licensed under the Apache License, Version 2.0
(https://www.apache.org/licenses/LICENSE-2.0). Copyright the Tesseract OCR
project authors (Google and contributors).

It is read by the Tesseract engine that PyMuPDF / MuPDF is built with
(app/ocr_engine.py), so OCR works with nothing else installed.
