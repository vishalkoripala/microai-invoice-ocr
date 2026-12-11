from typing import Dict, Any, List

def validate_extracted_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validates extracted invoice data against business rules:
    - Mandatory fields presence (Vendor, Invoice #, Date, Total)
    - Mathematical consistency (Subtotal + Tax - Discount ≈ Total)
    - Line items summation consistency
    - Low-confidence field alerts
    - Recommends status: 'READY_FOR_REVIEW' vs 'NEEDS_REVIEW'
    """
    flags = []
    vendor = data.get("vendor_name")
    inv_num = data.get("invoice_number")
    inv_date = data.get("invoice_date")
    subtotal = float(data.get("subtotal") or 0.0)
    tax = float(data.get("tax_amount") or 0.0)
    discount = float(data.get("discount") or 0.0)
    total = float(data.get("total_amount") or 0.0)
    conf = float(data.get("confidence_score") or 0.0)
    line_items = data.get("line_items") or []

    # 1. Mandatory Fields Check
    if not vendor or len(vendor.strip()) < 2:
        flags.append({
            "field": "vendor_name",
            "severity": "warning",
            "message": "Vendor name could not be detected with high certainty. Please review."
        })
    else:
        flags.append({
            "field": "vendor_name",
            "severity": "success",
            "message": f"Detected vendor: {vendor}"
        })

    if not inv_num:
        flags.append({
            "field": "invoice_number",
            "severity": "error",
            "message": "Invoice/Bill number is missing. Mandatory field."
        })
    else:
        flags.append({
            "field": "invoice_number",
            "severity": "success",
            "message": f"Invoice number: {inv_num}"
        })

    if not inv_date:
        flags.append({
            "field": "invoice_date",
            "severity": "warning",
            "message": "Invoice date could not be parsed into YYYY-MM-DD. Please confirm date."
        })
    else:
        flags.append({
            "field": "invoice_date",
            "severity": "success",
            "message": f"Invoice date: {inv_date}"
        })

    if total <= 0.0:
        flags.append({
            "field": "total_amount",
            "severity": "error",
            "message": "Total amount is zero or unparsed. Mandatory field."
        })

    # 2. Mathematical Consistency Check (Subtotal + Tax - Discount = Total)
    if total > 0:
        expected_total = round(subtotal + tax - discount, 2)
        diff = round(abs(expected_total - total), 2)
        if subtotal > 0 and diff > 0.05:
            flags.append({
                "field": "totals_math",
                "severity": "warning",
                "message": f"Totals mismatch: Subtotal ({subtotal}) + Tax ({tax}) - Discount ({discount}) = {expected_total}, but Total is {total} (difference: {diff})."
            })
        elif subtotal > 0:
            flags.append({
                "field": "totals_math",
                "severity": "success",
                "message": f"Financial totals mathematically verified ({subtotal} + {tax} - {discount} = {total})."
            })

    # 3. Line Items Consistency Check
    if line_items:
        items_total = round(sum(float(i.get("line_total", 0.0)) for i in line_items), 2)
        if items_total > 0 and subtotal > 0 and abs(items_total - subtotal) > 0.10:
            flags.append({
                "field": "line_items_sum",
                "severity": "info",
                "message": f"Sum of line items ({items_total}) differs slightly from subtotal ({subtotal})."
            })

    # 4. Low Confidence Score Check
    if conf < 70.0:
        flags.append({
            "field": "confidence_score",
            "severity": "warning",
            "message": f"Overall extraction confidence is {conf}%. Manual verification recommended."
        })

    # Determine recommended review status
    has_errors = any(f["severity"] == "error" for f in flags)
    status = "NEEDS_REVIEW" if has_errors or conf < 75.0 else "VERIFIED"

    notes = "; ".join(f["message"] for f in flags if f["severity"] in ("error", "warning"))

    return {
        "flags": flags,
        "recommended_status": status,
        "validation_notes": notes
    }
