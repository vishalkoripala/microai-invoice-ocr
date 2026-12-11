from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

class LineItemSchema(BaseModel):
    id: Optional[str] = None
    item_name: str
    quantity: float = 1.0
    unit_price: float = 0.0
    tax_percent: float = 0.0
    line_total: float = 0.0

class ValidationFlag(BaseModel):
    field: str
    severity: str  # 'error', 'warning', 'info', 'success'
    message: str

class ExtractedDocumentSchema(BaseModel):
    id: Optional[str] = None
    document_id: str
    vendor_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    gst_number: Optional[str] = None
    subtotal: float = 0.0
    tax_amount: float = 0.0
    discount: float = 0.0
    total_amount: float = 0.0
    currency: str = "USD"
    confidence_score: float = 0.0
    review_status: str = "NEEDS_REVIEW"
    validation_notes: Optional[str] = None
    line_items: List[LineItemSchema] = []
    validation_flags: List[ValidationFlag] = []

class ProcessRequest(BaseModel):
    document_id: str

class ReviewSaveRequest(BaseModel):
    vendor_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    gst_number: Optional[str] = None
    subtotal: float = 0.0
    tax_amount: float = 0.0
    discount: float = 0.0
    total_amount: float = 0.0
    currency: str = "USD"
    review_status: str = "APPROVED"  # APPROVED, REJECTED, VERIFIED, NEEDS_REVIEW
    notes: Optional[str] = None
    line_items: List[LineItemSchema] = []

class DocumentAuditLogSchema(BaseModel):
    id: str
    document_id: str
    event_type: str
    event_payload: Any
    created_at: str

class DocumentDetailResponse(BaseModel):
    document: Dict[str, Any]
    ocr_pages: List[Dict[str, Any]]
    extracted_data: Optional[ExtractedDocumentSchema] = None
    audit_logs: List[Dict[str, Any]] = []

class DocumentListItem(BaseModel):
    id: str
    user_id: str
    file_name: str
    mime_type: str
    upload_status: str
    created_at: str
    vendor_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    total_amount: Optional[float] = None
    currency: Optional[str] = None
    confidence_score: Optional[float] = None
    review_status: Optional[str] = None

class HistoryResponse(BaseModel):
    total_count: int
    documents: List[DocumentListItem]
    stats: Dict[str, int]
