import re
from datetime import datetime
from typing import List, Dict, Any, Tuple, Optional

# Currency regex and symbols map
CURRENCY_MAP = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "₹": "INR",
    "RS": "INR",
    "INR": "INR",
    "USD": "USD",
    "EUR": "EUR",
    "GBP": "GBP"
}

MONTH_MAP = {
    "jan": "01", "january": "01",
    "feb": "02", "february": "02",
    "mar": "03", "march": "03",
    "apr": "04", "april": "04",
    "may": "05",
    "jun": "06", "june": "06",
    "jul": "07", "july": "07",
    "aug": "08", "august": "08",
    "sep": "09", "september": "09",
    "oct": "10", "october": "10",
    "nov": "11", "november": "11",
    "dec": "12", "december": "12"
}

def clean_ocr_text(raw_text: str) -> str:
    """
    Standardize text line breaks, strip whitespace, and clean OCR artifacts.
    """
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    # Replace multiple spaces with single space
    lines = [re.sub(r"[ \t]+", " ", line.strip()) for line in text.split("\n")]
    return "\n".join(lines)

def parse_amount(val_str: str) -> float:
    """
    Safely parse financial amount string like '1,240.50' or '$ 450' into float.
    """
    if not val_str:
        return 0.0
    cleaned = re.sub(r"[^\d.]", "", val_str.replace(",", ""))
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return 0.0

def normalize_date(raw_date_str: str) -> Optional[str]:
    """
    Normalize various date formats into standard YYYY-MM-DD format.
    Handles:
    - 2026-10-18, 2026/10/18
    - 18/10/2026, 18-10-2026, 18.10.2026
    - 10/18/2026
    - 18 Oct 2026, 18 October 2026, Oct 18, 2026
    """
    if not raw_date_str:
        return None
    s = raw_date_str.strip().lower()
    
    # 1. ISO format: YYYY-MM-DD or YYYY/MM/DD
    m = re.search(r"\b(20\d{2})[-/.](0[1-9]|1[0-2])[-/.](0[1-9]|[12]\d|3[01])\b", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"

    # 2. Words: 18 Oct 2026 or 18 October 2026
    m = re.search(r"\b(0?[1-9]|[12]\d|3[01])\s+([a-z]{3,9})\s+(20\d{2})\b", s)
    if m:
        day = m.group(1).zfill(2)
        month_name = m.group(2)[:3]
        month = MONTH_MAP.get(month_name, "01")
        year = m.group(3)
        return f"{year}-{month}-{day}"

    # 3. Words: Oct 18, 2026 or October 18 2026
    m = re.search(r"\b([a-z]{3,9})\s+(0?[1-9]|[12]\d|3[01]),?\s+(20\d{2})\b", s)
    if m:
        month_name = m.group(1)[:3]
        month = MONTH_MAP.get(month_name, "01")
        day = m.group(2).zfill(2)
        year = m.group(3)
        return f"{year}-{month}-{day}"

    # 4. Numeric: DD/MM/YYYY or DD-MM-YYYY
    m = re.search(r"\b(0?[1-9]|[12]\d|3[01])[-/.](0?[1-9]|1[0-2])[-/.](20\d{2})\b", s)
    if m:
        day = m.group(1).zfill(2)
        month = m.group(2).zfill(2)
        year = m.group(3)
        return f"{year}-{month}-{day}"

    return None

def detect_currency(text: str) -> str:
    """
    Detect currency symbol or code from document text.
    """
    upper = text.upper()
    if "₹" in text or "INR" in upper or "RS." in upper or "RS " in upper or "RUPEES" in upper:
        return "INR"
    if "€" in text or "EUR" in upper:
        return "EUR"
    if "£" in text or "GBP" in upper:
        return "GBP"
    if "$" in text or "USD" in upper:
        return "USD"
    return "USD"

def extract_vendor_name(lines: List[str]) -> Tuple[Optional[str], float]:
    """
    Extracts the vendor/supplier name usually at the top of an invoice.
    """
    excluded_keywords = [
        "invoice", "tax invoice", "bill of supply", "cash memo", "receipt",
        "bill to", "ship to", "date", "invoice no", "phone", "email",
        "gstin", "gst no", "original for recipient", "duplicate for supplier",
        "purchase order", "delivery note"
    ]
    
    company_indicators = ["ltd", "limited", "inc", "corp", "corporation", "llc", "pvt", "solutions", "services", "technologies", "enterprises", "mart", "store", "hardware", "logistics", "studio", "supplies", "agency", "traders"]

    # Check top 8 lines
    candidates = []
    for idx, line in enumerate(lines[:8]):
        clean = line.strip()
        if not clean or len(clean) < 3 or len(clean) > 70:
            continue
        
        clean_lower = clean.lower()
        if any(ex in clean_lower for ex in excluded_keywords):
            continue
            
        # If contains numbers, colons, or OCR-noisy "Bill To"/"Ship To" prefix, skip
        if re.match(r"^(\d+|date|no:|tel:|phone:|bill\s*t[oa0]\b|ship\s*t[oa0]\b|customer\b)", clean_lower):
            continue

        score = 0.5
        # Reward company suffix indicators
        for ind in company_indicators:
            if re.search(rf"\b{ind}\b", clean_lower):
                score += 0.4
                break
        
        # Upper case bonus
        if clean.isupper() and len(clean.split()) <= 5:
            score += 0.15

        # Position penalty (earlier lines are more likely vendor name)
        score -= (idx * 0.05)
        candidates.append((clean, min(0.99, max(0.1, score))))

    if candidates:
        candidates.sort(key=lambda x: x[1], reverse=True)
        return candidates[0]
    return (None, 0.0)

def extract_invoice_number(text: str) -> Tuple[Optional[str], float]:
    # Priority 1: standard formatted codes like INV-2026-9041, AHS-2026-5812, etc.
    code_match = re.search(r"\b([A-Z]{2,5}[-_/][0-9]{3,}[-_/][0-9A-Za-z]+)\b", text)
    if code_match:
        return (code_match.group(1).strip(), 0.98)

    code_match2 = re.search(r"\b([A-Z]{2,5}[-_/][0-9A-Za-z]{3,12})\b", text)
    if code_match2:
        val = code_match2.group(1).strip()
        if not re.match(r"^(PAGE|USD|EUR|GBP|INR|TOTAL|DATE|TAX)$", val, re.IGNORECASE):
            return (val, 0.95)

    patterns = [
        r"\b(?:invoice\s*(?:no|number|#|id)|inv\s*(?:no|number|#|id))\s*[:#.-]?\s*([A-Za-z0-9\-_/]{3,30})",
        r"\b(?:bill\s*(?:no|number|#|id)|receipt\s*(?:no|#))\s*[:#.-]?\s*([A-Za-z0-9\-_/]{3,30})",
        r"\b(?:invoice)\s*[:#.-]\s*([A-Za-z0-9\-_/]{3,30})"
    ]
    excluded_values = {"oice", "invoice", "receipt", "bill", "tax", "date", "total", "page", "usd", "inr", "due", "status"}
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            val = m.group(1).strip()
            if len(val) >= 3 and val.lower() not in excluded_values:
                return (val, 0.95)
    return (None, 0.0)

def extract_dates(text: str) -> Tuple[Optional[str], float, Optional[str], float]:
    inv_date, inv_conf = None, 0.0
    due_date, due_conf = None, 0.0

    # Invoice date search
    inv_date_patterns = [
        r"(?:invoice\s*date|date\s*of\s*issue|issue\s*date|bill\s*date|dated)\s*[:#.-]?\s*([0-9A-Za-z\s,\/\.\-]{6,25})",
        r"(?:date)\s*[:#.-]\s*([0-9A-Za-z\s,\/\.\-]{6,25})"
    ]
    for p in inv_date_patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            cand = normalize_date(m.group(1))
            if cand:
                inv_date, inv_conf = cand, 0.95
                break

    # Due date search
    due_date_patterns = [
        r"(?:due\s*date|payment\s*due|pay\s*by|valid\s*until)\s*[:#.-]?\s*([0-9A-Za-z\s,\/\.\-]{6,25})"
    ]
    for p in due_date_patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            cand = normalize_date(m.group(1))
            if cand:
                due_date, due_conf = cand, 0.92
                break

    # Fallback: find any date on top 15 lines if invoice date wasn't labeled
    if not inv_date:
        for line in text.split("\n")[:15]:
            d = normalize_date(line)
            if d:
                inv_date, inv_conf = d, 0.65
                break

    return (inv_date, inv_conf, due_date, due_conf)

def extract_gst_number(text: str) -> Tuple[Optional[str], float]:
    # Standard 15-character Indian GSTIN
    m = re.search(r"\b\d{2}[A-Z]{5}\d{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}\b", text)
    if m:
        return (m.group(0), 0.98)
    
    # Generic Tax ID / VAT
    m2 = re.search(r"(?:gstin|gst\s*no|vat\s*reg|tax\s*id|ein)\s*[:#.-]?\s*([A-Za-z0-9\-_]{6,20})", text, re.IGNORECASE)
    if m2:
        return (m2.group(1).strip(), 0.88)
        
    return (None, 0.0)

def extract_totals(text: str) -> Dict[str, Tuple[float, float]]:
    """
    Extracts subtotal, tax amount, discount, and grand total.
    Handles symbols/codes ($, ₹, €, £, INR, USD, EUR, GBP, Rs.), parenthetical rates like Tax (18%):,
    and cell-per-line PDF layouts where the label and amount appear on consecutive lines.
    """
    res = {
        "subtotal": (0.0, 0.0),
        "tax_amount": (0.0, 0.0),
        "discount": (0.0, 0.0),
        "total_amount": (0.0, 0.0)
    }
    curr_prefix = r"(?:(?:[$₹€£]|INR|USD|EUR|GBP|Rs\.?)\s*)?"
    opt_pct = r"(?:\s*\([^)]{1,18}\))?"

    # Grand Total patterns
    total_patterns = [
        rf"(?:grand\s*total(?:\s*payable)?|total\s*amount|total\s*due|amount\s*payable|invoice\s*total|balance\s*due){opt_pct}\s*[:#.-]?\s*{curr_prefix}([0-9,]+\.?[0-9]{{0,2}})",
        rf"(?:\btotal\b){opt_pct}\s*[:#.-]?\s*{curr_prefix}([0-9,]+\.?[0-9]{{0,2}})"
    ]
    for p in total_patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            val = parse_amount(m.group(1))
            if val > 0:
                res["total_amount"] = (val, 0.95)
                break

    # Subtotal patterns
    subtotal_patterns = [
        rf"(?:consignment\s*subtotal|sub\s*total|subtotal|taxable\s*value|net\s*amount){opt_pct}\s*[:#.-]?\s*{curr_prefix}([0-9,]+\.?[0-9]{{0,2}})"
    ]
    for p in subtotal_patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            val = parse_amount(m.group(1))
            if val > 0:
                res["subtotal"] = (val, 0.92)
                break

    # Tax amount patterns
    tax_patterns = [
        rf"(?:gst\s*tax\s*amount|tax\s*amount|total\s*tax|sales\s*tax|vat\s*amount|gst\s*amount|cgst\s*\+\s*sgst|igst){opt_pct}\s*[:#.-]?\s*{curr_prefix}([0-9,]+\.?[0-9]{{0,2}})",
        rf"(?:\btax\b|\bgst\b){opt_pct}\s*[:#.-]?\s*{curr_prefix}([0-9,]+\.?[0-9]{{0,2}})"
    ]
    for p in tax_patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            val = parse_amount(m.group(1))
            if val > 0:
                res["tax_amount"] = (val, 0.88)
                break

    # Discount patterns
    discount_patterns = [
        rf"(?:freight\s*discount|less\s*discount|discount|rebate|promo){opt_pct}\s*[:#.-]?\s*{curr_prefix}([0-9,]+\.?[0-9]{{0,2}})"
    ]
    for p in discount_patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            val = parse_amount(m.group(1))
            res["discount"] = (val, 0.85)
            break

    return res

def extract_line_items(text: str) -> List[Dict[str, Any]]:
    """
    Extracts tabular line items: Item name, quantity, unit price, tax %, line total.
    Supports both single-row horizontal text and vertical cell-per-line PDF extraction.
    """
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    items = []

    table_started = False
    stop_keywords = ["subtotal", "sub total", "consignment subtotal", "grand total", "tax amount", "tax (", "notes", "terms", "payment info", "bank details", "thank you", "authorized signatory", "continued on page"]
    header_tokens = {"item description", "item name / description", "consignment item details", "qty", "quantity", "units", "unit price", "unit price ($)", "unit rate", "tax %", "line total", "line total ($)", "total (inr)", "amount", "rate", "description", "service description"}

    def _is_pure_number(s: str) -> Optional[float]:
        if re.match(r"^[$₹€£]?\s*[0-9,]+\.?[0-9]{0,2}\s*%?$", s):
            return parse_amount(s)
        return None

    i = 0
    while i < len(lines):
        line = lines[i]
        line_lower = line.lower()

        if not table_started:
            if ("desc" in line_lower or "item" in line_lower or "particular" in line_lower):
                if ("qty" in line_lower or "price" in line_lower or "rate" in line_lower or "amount" in line_lower or "total" in line_lower) or (
                    i + 1 < len(lines) and lines[i + 1].lower() in header_tokens
                ):
                    table_started = True
                    # Skip any standalone vertical header lines right after the first header cell
                    i += 1
                    while i < len(lines) and lines[i].lower() in header_tokens:
                        i += 1
                    continue
            i += 1
            continue

        # Skip repeated header tokens or page separators
        if line_lower in header_tokens:
            i += 1
            continue

        if any(k in line_lower for k in stop_keywords):
            break

        # Case A: Horizontal single-line item (description + >=2 numbers on same line)
        numbers = re.findall(r"[$₹€£]?\s*([0-9,]+\.?[0-9]{0,2})", line)
        if len(numbers) >= 2 and _is_pure_number(line) is None:
            first_num_match = re.search(r"[$₹€£]?\s*([0-9,]+\.?[0-9]{0,2})", line)
            desc = line[:first_num_match.start()].strip() if first_num_match else ""
            if not desc or len(desc) < 2:
                desc = f"Item {len(items) + 1}"
            desc = re.sub(r"^[0-9]+[.)]\s*", "", desc).strip()
            clean_nums = [parse_amount(n) for n in numbers if parse_amount(n) > 0]
            if len(clean_nums) == 2:
                if clean_nums[0] < 100 and clean_nums[1] >= clean_nums[0]:
                    qty, total = clean_nums[0], clean_nums[1]
                    price = round(total / qty, 2) if qty > 0 else total
                else:
                    qty, price, total = 1.0, clean_nums[0], clean_nums[1]
                items.append({"item_name": desc, "quantity": qty, "unit_price": price, "tax_percent": 0.0, "line_total": total})
            elif len(clean_nums) >= 3:
                qty, price, total = clean_nums[0], clean_nums[1], clean_nums[-1]
                tax_p = clean_nums[2] if len(clean_nums) >= 4 and clean_nums[2] <= 50.0 else 0.0
                items.append({"item_name": desc, "quantity": qty, "unit_price": price, "tax_percent": tax_p, "line_total": total})
            i += 1
            continue

        # Case B: Vertical cell-per-line PDF row (description line followed by 3 or 4 numeric lines)
        if _is_pure_number(line) is None and not re.match(r"^(total|tax|discount|gst|page|reference)\b", line_lower):
            nums_block = []
            j = i + 1
            while j < len(lines) and len(nums_block) < 4:
                val = _is_pure_number(lines[j])
                if val is None:
                    break
                nums_block.append((lines[j], val))
                j += 1
            if len(nums_block) >= 3:
                desc = re.sub(r"^[0-9]+[.)]\s*", "", line).strip()
                qty = nums_block[0][1]
                price = nums_block[1][1]
                tax_p = 0.0
                total = nums_block[-1][1]
                if len(nums_block) == 4 and ("%" in nums_block[2][0] or nums_block[2][1] <= 50.0):
                    tax_p = nums_block[2][1]
                items.append({
                    "item_name": desc,
                    "quantity": qty if qty > 0 else 1.0,
                    "unit_price": price,
                    "tax_percent": tax_p,
                    "line_total": total
                })
                i = j
                continue

        i += 1

    if not items:
        items.append({
            "item_name": "Standard Document Item / Service",
            "quantity": 1.0,
            "unit_price": 0.0,
            "tax_percent": 0.0,
            "line_total": 0.0
        })

    return items

def parse_document_text(raw_text: str) -> Dict[str, Any]:
    """
    Master parser turning raw OCR text into structured invoice fields.
    """
    clean_text = clean_ocr_text(raw_text)
    lines = clean_text.split("\n")

    vendor_name, vendor_conf = extract_vendor_name(lines)
    invoice_number, inv_num_conf = extract_invoice_number(clean_text)
    invoice_date, date_conf, due_date, due_conf = extract_dates(clean_text)
    gst_number, gst_conf = extract_gst_number(clean_text)
    currency = detect_currency(clean_text)
    totals = extract_totals(clean_text)
    line_items = extract_line_items(clean_text)

    subtotal_val, subtotal_conf = totals["subtotal"]
    tax_val, tax_conf = totals["tax_amount"]
    discount_val, disc_conf = totals["discount"]
    total_val, total_conf = totals["total_amount"]

    # If subtotal is 0 but line items sum up, compute subtotal
    if subtotal_val == 0.0 and line_items:
        computed_subtotal = round(sum(item["line_total"] for item in line_items if item["line_total"] > 0), 2)
        if computed_subtotal > 0:
            subtotal_val = computed_subtotal
            subtotal_conf = 0.80

    # If total is 0 but subtotal and tax are present, compute total
    if total_val == 0.0 and (subtotal_val > 0 or tax_val > 0):
        total_val = round(subtotal_val + tax_val - discount_val, 2)
        total_conf = 0.85

    # If single item has 0 price/total, align with total
    if len(line_items) == 1 and line_items[0]["line_total"] == 0.0 and total_val > 0:
        line_items[0]["unit_price"] = subtotal_val if subtotal_val > 0 else total_val
        line_items[0]["line_total"] = subtotal_val if subtotal_val > 0 else total_val

    # Calculate overall confidence score (0-100)
    conf_weights = [
        (vendor_conf, 0.20),
        (inv_num_conf, 0.25),
        (date_conf, 0.20),
        (total_conf, 0.25),
        (subtotal_conf, 0.10)
    ]
    total_weight = sum(w for _, w in conf_weights)
    overall_conf = round(sum(c * w for c, w in conf_weights) / total_weight * 100, 1) if total_weight > 0 else 50.0

    return {
        "vendor_name": vendor_name,
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "due_date": due_date,
        "gst_number": gst_number,
        "currency": currency,
        "subtotal": subtotal_val,
        "tax_amount": tax_val,
        "discount": discount_val,
        "total_amount": total_val,
        "confidence_score": overall_conf,
        "line_items": line_items,
        "field_confidences": {
            "vendor_name": round(vendor_conf * 100, 1),
            "invoice_number": round(inv_num_conf * 100, 1),
            "invoice_date": round(date_conf * 100, 1),
            "due_date": round(due_conf * 100, 1),
            "gst_number": round(gst_conf * 100, 1),
            "subtotal": round(subtotal_conf * 100, 1),
            "tax_amount": round(tax_conf * 100, 1),
            "total_amount": round(total_conf * 100, 1)
        }
    }
