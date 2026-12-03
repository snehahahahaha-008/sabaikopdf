import os
import time
from google.genai import types

OCR_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def ocr_pdf_page(gemini_client, page) -> str:
    """Turn a scanned PDF page into an image and read its Nepali/English text."""
    pixmap = page.get_pixmap(dpi=200)
    image_bytes = pixmap.tobytes("png")

    prompt = (
        "Transcribe all text visible in this document page accurately. "
        "Preserve Nepali (Devanagari) and English text exactly as written. "
        "If the page is completely blank, return an empty string. "
        "Return only the transcribed text, with no extra commentary."
    )

    for attempt in range(3):
        try:
            response = gemini_client.models.generate_content(
                model=OCR_MODEL,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                    prompt,
                ],
            )
            return (response.text or "").strip()
        except Exception as e:
            if "429" in str(e) and attempt < 2:
                print("OCR rate limit hit — waiting 15 seconds...")
                time.sleep(15)
            else:
                print(f"OCR skipped on page due to error: {e}")
                return ""

    return ""