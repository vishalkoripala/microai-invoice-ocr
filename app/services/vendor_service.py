from typing import Optional, Dict, Any, List
from app.database import upsert_vendor_from_invoice, get_all_vendors, get_vendor_by_id, update_vendor_details
from app.logger import logger

def sync_vendor_from_invoice(extracted_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Synchronize vendor intelligence metrics from extracted invoice data."""
    vendor_name = extracted_data.get("vendor_name")
    if not vendor_name:
        return None
    gstin = extracted_data.get("gst_number")
    amount = float(extracted_data.get("total_amount") or 0.0)
    try:
        vendor = upsert_vendor_from_invoice(vendor_name, gstin, amount)
        logger.info(f"Synchronized vendor '{vendor_name}' (Total Spend: {vendor.get('total_spend', 0)})")
        return vendor
    except Exception as e:
        logger.error(f"Failed to sync vendor '{vendor_name}': {e}")
        return None
