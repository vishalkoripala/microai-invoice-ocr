import os
import io
from pathlib import Path
from typing import List, Dict, Any
from PIL import Image, ImageEnhance, ImageFilter
import pytesseract
from pypdf import PdfReader
from app.config import TESSERACT_CMD, OCR_DEBUG_DIR
from app.database import save_ocr_text

# Protect against decompression bomb attacks
Image.MAX_IMAGE_PIXELS = 25_000_000

if TESSERACT_CMD:
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

def preprocess_image(image_path: Path) -> Image.Image:
    """
    Enhance contrast and convert to grayscale for optimal Tesseract OCR quality.
    """
    with Image.open(image_path) as img:
        # Convert RGBA / P to RGB
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")

        # Grayscale conversion
        gray = img.convert("L")

        # Mild contrast enhancement
        enhanced = ImageEnhance.Contrast(gray).enhance(1.8)

        # Mild sharpness enhancement
        sharp = ImageEnhance.Sharpness(enhanced).enhance(1.5)
        return sharp.copy()

def extract_text_from_image(image_path: Path) -> str:
    """
    Extract text from an image file using Tesseract OCR.
    """
    try:
        processed_img = preprocess_image(image_path)
        text = pytesseract.image_to_string(processed_img, config="--psm 6")
        if not text.strip():
            # Fallback to default PSM
            text = pytesseract.image_to_string(processed_img)
        return text.strip()
    except Exception:
        # Fallback to direct OCR if enhancement failed
        try:
            with Image.open(image_path) as raw_img:
                return pytesseract.image_to_string(raw_img).strip()
        except Exception as e2:
            return f"[OCR Error: {str(e2)}]"

def extract_text_from_pdf(pdf_path: Path) -> List[Dict[str, Any]]:
    """
    Extract text page-by-page from a PDF file.
    Uses pypdf for digital PDFs, and extracts embedded images if needed.
    """
    pages_text = []
    try:
        reader = PdfReader(str(pdf_path))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:
                return [{
                    "page_number": 1,
                    "raw_text": "[Encrypted PDF: Password required to extract text]"
                }]

        if len(reader.pages) == 0:
            return [{"page_number": 1, "raw_text": "[Empty PDF Document]"}]

        for idx, page in enumerate(reader.pages):
            page_num = idx + 1
            extracted = page.extract_text() or ""
            
            # If digital text extraction is sparse and page contains images, OCR the images
            if len(extracted.strip()) < 40 and hasattr(page, "images") and len(page.images) > 0:
                img_texts = []
                for img_file in page.images:
                    try:
                        temp_img = Image.open(io.BytesIO(img_file.data))
                        img_t = pytesseract.image_to_string(temp_img)
                        if img_t.strip():
                            img_texts.append(img_t.strip())
                    except Exception:
                        pass
                if img_texts:
                    extracted = "\n".join(img_texts)
            
            pages_text.append({
                "page_number": page_num,
                "raw_text": extracted.strip()
            })
    except Exception as e:
        pages_text.append({
            "page_number": 1,
            "raw_text": f"[PDF Parsing Error: {str(e)}]"
        })
    return pages_text

def run_ocr_pipeline(document_id: str, file_path_str: str, mime_type: str) -> List[Dict[str, Any]]:
    """
    Executes the OCR extraction pipeline on the uploaded document.
    Saves raw OCR text to files and database.
    """
    file_path = Path(file_path_str)
    pages_output = []

    if mime_type == "application/pdf" or file_path.suffix.lower() == ".pdf":
        pages_output = extract_text_from_pdf(file_path)
    else:
        text = extract_text_from_image(file_path)
        pages_output = [{"page_number": 1, "raw_text": text}]

    # Save to debug files & database
    for page in pages_output:
        p_num = page["page_number"]
        raw = page["raw_text"]
        save_ocr_text(document_id, p_num, raw)

        # Save debug file
        debug_file = OCR_DEBUG_DIR / f"{document_id}_p{p_num}.txt"
        try:
            with open(debug_file, "w", encoding="utf-8") as f:
                f.write(raw)
        except Exception:
            pass

    return pages_output
