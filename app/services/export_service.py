import io
import csv
import json
from typing import Dict, Any

def sanitize_csv_cell(val: Any) -> Any:
    """
    Prevents CSV Formula Injection (DDE injection) by prepending a single quote
    if string value starts with =, +, -, @, tab, or carriage return.
    """
    if val is None:
        return ""
    if isinstance(val, str):
        val_str = val.strip()
        if val_str.startswith(("=", "+", "-", "@", "\t", "\r")):
            return f"'{val_str}"
        return val_str
    return val

def export_as_json(document: Dict[str, Any], extracted: Dict[str, Any]) -> str:
    """
    Format complete invoice and line items as formatted JSON string.
    """
    export_payload = {
        "invoice_metadata": {
            "document_id": document.get("id"),
            "file_name": document.get("file_name"),
            "uploaded_at": document.get("created_at"),
            "review_status": extracted.get("review_status"),
            "confidence_score": extracted.get("confidence_score")
        },
        "invoice_header": {
            "vendor_name": extracted.get("vendor_name"),
            "invoice_number": extracted.get("invoice_number"),
            "invoice_date": extracted.get("invoice_date"),
            "due_date": extracted.get("due_date"),
            "gst_number": extracted.get("gst_number"),
            "currency": extracted.get("currency", "USD")
        },
        "financial_summary": {
            "subtotal": extracted.get("subtotal", 0.0),
            "tax_amount": extracted.get("tax_amount", 0.0),
            "discount": extracted.get("discount", 0.0),
            "total_amount": extracted.get("total_amount", 0.0)
        },
        "line_items": extracted.get("line_items", []),
        "validation_notes": extracted.get("validation_notes", "")
    }
    return json.dumps(export_payload, indent=2)

def export_as_csv(document: Dict[str, Any], extracted: Dict[str, Any]) -> str:
    """
    Format invoice line items and header into ERP/MSME accounting-compatible CSV string.
    """
    output = io.StringIO()
    writer = csv.writer(output)

    # Header Row
    writer.writerow([
        "Invoice Number",
        "Invoice Date",
        "Due Date",
        "Vendor Name",
        "GST/Tax ID",
        "Currency",
        "Item Description",
        "Quantity",
        "Unit Price",
        "Tax Percent",
        "Line Total",
        "Subtotal",
        "Tax Amount",
        "Discount",
        "Grand Total",
        "Review Status"
    ])

    line_items = extracted.get("line_items", [])
    if not line_items:
        # Write single summary row
        row = [
            extracted.get("invoice_number", ""),
            extracted.get("invoice_date", ""),
            extracted.get("due_date", ""),
            extracted.get("vendor_name", ""),
            extracted.get("gst_number", ""),
            extracted.get("currency", "USD"),
            "General Invoice Total",
            1,
            extracted.get("total_amount", 0.0),
            0.0,
            extracted.get("total_amount", 0.0),
            extracted.get("subtotal", 0.0),
            extracted.get("tax_amount", 0.0),
            extracted.get("discount", 0.0),
            extracted.get("total_amount", 0.0),
            extracted.get("review_status", "")
        ]
        writer.writerow([sanitize_csv_cell(c) for c in row])
    else:
        for item in line_items:
            row = [
                extracted.get("invoice_number", ""),
                extracted.get("invoice_date", ""),
                extracted.get("due_date", ""),
                extracted.get("vendor_name", ""),
                extracted.get("gst_number", ""),
                extracted.get("currency", "USD"),
                item.get("item_name", ""),
                item.get("quantity", 1),
                item.get("unit_price", 0.0),
                item.get("tax_percent", 0.0),
                item.get("line_total", 0.0),
                extracted.get("subtotal", 0.0),
                extracted.get("tax_amount", 0.0),
                extracted.get("discount", 0.0),
                extracted.get("total_amount", 0.0),
                extracted.get("review_status", "")
            ]
            writer.writerow([sanitize_csv_cell(c) for c in row])

    return output.getvalue()
