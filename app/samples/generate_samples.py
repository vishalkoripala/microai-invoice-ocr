import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from app.config import SAMPLES_DIR

def create_digital_invoice_pdf(output_path: Path):
    """Category 1: Clean digital invoice PDF"""
    c = canvas.Canvas(str(output_path), pagesize=letter)
    width, height = letter

    # Header
    c.setFont("Helvetica-Bold", 20)
    c.drawString(50, height - 60, "TECHCORP CLOUD SOLUTIONS LTD")
    
    c.setFont("Helvetica", 10)
    c.drawString(50, height - 78, "Plot 42, Cyber Gateway, Hitec City, Hyderabad - 500081")
    c.drawString(50, height - 92, "GSTIN: 36AABCT1332M1ZQ | info@techcorpcloud.com")

    # Invoice Details Box
    c.setFont("Helvetica-Bold", 14)
    c.drawString(380, height - 60, "TAX INVOICE")
    c.setFont("Helvetica", 10)
    c.drawString(380, height - 78, "Invoice No: INV-2026-9041")
    c.drawString(380, height - 92, "Invoice Date: 2026-10-14")
    c.drawString(380, height - 106, "Due Date: 2026-10-28")

    c.setStrokeColorRGB(0.8, 0.8, 0.8)
    c.line(50, height - 120, width - 50, height - 120)

    # Bill To
    c.setFont("Helvetica-Bold", 11)
    c.drawString(50, height - 140, "BILL TO:")
    c.setFont("Helvetica", 10)
    c.drawString(50, height - 155, "Global Retail Ventures Inc.")
    c.drawString(50, height - 168, "Suite 500, Enterprise Tower")
    c.drawString(50, height - 181, "GSTIN: 29AABCU9821L1Z8")

    # Table Header
    y = height - 220
    c.setFillColorRGB(0.92, 0.94, 0.98)
    c.rect(50, y - 5, width - 100, 20, fill=1, stroke=0)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(55, y, "Item Description")
    c.drawString(290, y, "Qty")
    c.drawString(360, y, "Unit Price ($)")
    c.drawString(480, y, "Line Total ($)")

    # Table Rows
    items = [
        ("Cloud Server Hosting - Platinum Tier", "1", "450.00", "450.00"),
        ("Managed Kubernetes Cluster Maintenance", "2", "200.00", "400.00"),
        ("SSL Wildcard Certificate (Annual)", "1", "90.00", "90.00"),
        ("Database Backup Storage 500GB", "1", "60.00", "60.00")
    ]
    
    c.setFont("Helvetica", 10)
    for desc, qty, price, total in items:
        y -= 25
        c.drawString(55, y, desc)
        c.drawString(295, y, qty)
        c.drawString(370, y, price)
        c.drawString(490, y, total)
        c.setStrokeColorRGB(0.9, 0.9, 0.9)
        c.line(50, y - 5, width - 50, y - 5)

    # Totals Section
    y -= 40
    c.setFont("Helvetica", 11)
    c.drawString(360, y, "Subtotal:")
    c.drawString(490, y, "$ 1000.00")

    y -= 20
    c.drawString(360, y, "Tax (18%):")
    c.drawString(490, y, "$ 180.00")

    y -= 20
    c.drawString(360, y, "Discount:")
    c.drawString(490, y, "$ 30.00")

    y -= 25
    c.setFont("Helvetica-Bold", 12)
    c.drawString(360, y, "Grand Total:")
    c.drawString(490, y, "$ 1150.00")

    c.save()

def create_table_items_invoice_pdf(output_path: Path):
    """Category 4: Invoice with table line items & GST breakdown"""
    c = canvas.Canvas(str(output_path), pagesize=letter)
    width, height = letter

    c.setFont("Helvetica-Bold", 18)
    c.drawString(50, height - 55, "APEX HARDWARE SUPPLIES PVT LTD")
    c.setFont("Helvetica", 9)
    c.drawString(50, height - 70, "Industrial Estate Phase 2, Peenya, Bengaluru")
    c.drawString(50, height - 82, "GSTIN: 29AABCA4589K1Z4 | Email: sales@apexhardware.in")

    c.setFont("Helvetica-Bold", 12)
    c.drawString(400, height - 55, "COMMERCIAL INVOICE")
    c.setFont("Helvetica", 9)
    c.drawString(400, height - 70, "Invoice #: AHS-2026-5812")
    c.drawString(400, height - 82, "Invoice Date: 2026-10-16")
    c.drawString(400, height - 94, "Due Date: 2026-11-05")

    c.line(50, height - 105, width - 50, height - 105)

    y = height - 130
    c.drawString(50, y, "Customer: Metro Builders & Contractors Ltd")
    c.drawString(50, y - 12, "GSTIN: 29AAACM2233P1Z9")

    # Table
    y = height - 170
    c.setFillColorRGB(0.94, 0.94, 0.94)
    c.rect(50, y - 5, width - 100, 18, fill=1, stroke=0)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(55, y, "Item Name / Description")
    c.drawString(280, y, "Quantity")
    c.drawString(350, y, "Unit Price")
    c.drawString(420, y, "Tax %")
    c.drawString(490, y, "Total (INR)")

    items = [
        ("Industrial Grade Hex Bolts M12 (Box of 100)", "5", "800.00", "18%", "4000.00"),
        ("Stainless Steel Anchor Fasteners", "10", "350.00", "18%", "3500.00"),
        ("Heavy Duty Safety Gloves (Pack of 12)", "4", "650.00", "12%", "2600.00"),
        ("Diamond Core Drill Bits 10mm", "2", "1200.00", "18%", "2400.00"),
        ("Anti-Corrosive Zinc Primer Spray 500ml", "6", "450.00", "18%", "2700.00")
    ]

    c.setFont("Helvetica", 9)
    for name, qty, rate, tax_p, total in items:
        y -= 22
        c.drawString(55, y, name)
        c.drawString(290, y, qty)
        c.drawString(360, y, rate)
        c.drawString(425, y, tax_p)
        c.drawString(495, y, total)
        c.setStrokeColorRGB(0.92, 0.92, 0.92)
        c.line(50, y - 4, width - 50, y - 4)

    y -= 35
    c.setFont("Helvetica", 10)
    c.drawString(360, y, "Subtotal:")
    c.drawString(490, y, "INR 15200.00")
    y -= 18
    c.drawString(360, y, "Tax Amount (18%):")
    c.drawString(490, y, "INR 2736.00")
    y -= 18
    c.drawString(360, y, "Discount:")
    c.drawString(490, y, "INR 500.00")
    y -= 22
    c.setFont("Helvetica-Bold", 11)
    c.drawString(360, y, "Grand Total:")
    c.drawString(490, y, "INR 17436.00")

    c.save()

def create_missing_tax_invoice_pdf(output_path: Path):
    """Category 5: Invoice with missing tax fields (Freelance / Tax-Exempt)"""
    c = canvas.Canvas(str(output_path), pagesize=letter)
    width, height = letter

    c.setFont("Helvetica-Bold", 18)
    c.drawString(50, height - 60, "CREATIVE DESIGN STUDIO")
    c.setFont("Helvetica", 10)
    c.drawString(50, height - 76, "Freelance Digital Design & Branding")
    c.drawString(50, height - 90, "contact@creativedesignstudio.co")

    c.setFont("Helvetica-Bold", 12)
    c.drawString(390, height - 60, "SERVICE INVOICE")
    c.setFont("Helvetica", 10)
    c.drawString(390, height - 76, "Invoice No: CDS-2026-104")
    c.drawString(390, height - 90, "Invoice Date: 2026-10-12")

    c.line(50, height - 110, width - 50, height - 110)

    c.drawString(50, height - 135, "Client: Startup Wave Labs")
    c.drawString(50, height - 150, "Tax Category: Small Provider Exemption (No Tax Applicable)")

    y = height - 190
    c.setFont("Helvetica-Bold", 10)
    c.drawString(55, y, "Description")
    c.drawString(320, y, "Hours")
    c.drawString(400, y, "Hourly Rate")
    c.drawString(490, y, "Amount")

    c.setFont("Helvetica", 10)
    y -= 25
    c.drawString(55, y, "UI/UX Redesign for Mobile App")
    c.drawString(330, y, "30")
    c.drawString(410, y, "$ 45.00")
    c.drawString(495, y, "$ 1350.00")

    y -= 25
    c.drawString(55, y, "Brand Identity & Iconography Kit")
    c.drawString(330, y, "1")
    c.drawString(410, y, "$ 450.00")
    c.drawString(495, y, "$ 450.00")

    y -= 45
    c.drawString(380, y, "Subtotal:")
    c.drawString(495, y, "$ 1800.00")
    y -= 20
    c.drawString(380, y, "Tax Amount:")
    c.drawString(495, y, "$ 0.00")
    y -= 25
    c.setFont("Helvetica-Bold", 12)
    c.drawString(380, y, "Total Amount:")
    c.drawString(495, y, "$ 1800.00")

    c.save()

def create_multipage_invoice_pdf(output_path: Path):
    """Category 6: Invoice with multiple pages & delivery notes"""
    c = canvas.Canvas(str(output_path), pagesize=letter)
    width, height = letter

    # Page 1
    c.setFont("Helvetica-Bold", 18)
    c.drawString(50, height - 60, "BHARAT LOGISTICS & TRADING CORP")
    c.setFont("Helvetica", 9)
    c.drawString(50, height - 76, "Central Warehouse Complex, Sector 18, Gurugram, Haryana")
    c.drawString(50, height - 88, "GSTIN: 06AAACB7788P1Z3 | delivery@bharattrading.in")

    c.setFont("Helvetica-Bold", 12)
    c.drawString(380, height - 60, "DELIVERY NOTE / INVOICE (Page 1/2)")
    c.setFont("Helvetica", 9)
    c.drawString(380, height - 76, "Invoice No: BLT-2026-8911")
    c.drawString(380, height - 88, "Invoice Date: 2026-10-15")
    c.drawString(380, height - 100, "Due Date: 2026-11-15")

    c.line(50, height - 115, width - 50, height - 115)

    y = height - 150
    c.setFont("Helvetica-Bold", 10)
    c.drawString(55, y, "Consignment Item Details")
    c.drawString(320, y, "Units")
    c.drawString(400, y, "Unit Rate")
    c.drawString(490, y, "Total (INR)")

    items = [
        ("Solar Photovoltaic Modules 400W Monocrystalline", "40", "4200.00", "168000.00"),
        ("Grid Tie Solar Inverter 15kW Three Phase", "2", "38500.00", "77000.00"),
        ("Aluminum Mounting Structure Rails (Pair)", "30", "1100.00", "33000.00")
    ]
    c.setFont("Helvetica", 9)
    for desc, u, r, t in items:
        y -= 25
        c.drawString(55, y, desc)
        c.drawString(330, y, u)
        c.drawString(410, y, r)
        c.drawString(495, y, t)

    c.setFont("Helvetica-Oblique", 9)
    c.drawString(50, 40, "Continued on Page 2 for GRN inspection and totals...")
    c.showPage()

    # Page 2
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, height - 60, "BHARAT LOGISTICS & TRADING CORP - (Page 2/2)")
    c.setFont("Helvetica", 9)
    c.drawString(50, height - 76, "Reference Invoice: BLT-2026-8911 | Consignment Inspection Approved")

    c.line(50, height - 90, width - 50, height - 90)

    y = height - 120
    c.drawString(55, y, "Solar DC Cable 4 sq mm (Roll of 100m)")
    c.drawString(330, y, "10")
    c.drawString(410, y, "1800.00")
    c.drawString(495, y, "18000.00")

    y -= 60
    c.setFont("Helvetica-Bold", 10)
    c.drawString(350, y, "Consignment Subtotal:")
    c.drawString(495, y, "INR 296000.00")
    y -= 20
    c.drawString(350, y, "GST Tax Amount (18%):")
    c.drawString(495, y, "INR 53280.00")
    y -= 20
    c.drawString(350, y, "Freight Discount:")
    c.drawString(495, y, "INR 4280.00")
    y -= 25
    c.setFont("Helvetica-Bold", 12)
    c.drawString(350, y, "Grand Total Payable:")
    c.drawString(495, y, "INR 345000.00")

    c.save()

def create_scanned_invoice_image(output_path: Path):
    """Category 2: Scanned invoice image (PNG)"""
    img = Image.new("RGB", (900, 1150), color=(248, 248, 246))
    draw = ImageDraw.Draw(img)

    # Simulate realistic scan lines & text
    draw.text((60, 60), "APOLLO FREIGHT & LOGISTICS SERVICES", fill=(30, 30, 30))
    draw.text((60, 85), "Airport Cargo Hub, Gate 4, New Delhi - 110037", fill=(70, 70, 70))
    draw.text((60, 105), "GSTIN: 07AAACA9922K1ZL | Tel: +91 11 2565 8900", fill=(70, 70, 70))

    draw.text((540, 60), "INVOICE: AFS-2026-7832", fill=(20, 20, 20))
    draw.text((540, 85), "Invoice Date: 2026-10-17", fill=(40, 40, 40))
    draw.text((540, 105), "Due Date: 2026-11-01", fill=(40, 40, 40))

    draw.line([(50, 140), (850, 140)], fill=(180, 180, 180), width=2)

    draw.text((60, 160), "Bill To: Pioneer Manufacturing Pvt Ltd", fill=(30, 30, 30))
    draw.text((60, 180), "Plant 3, MIDC Industrial Area, Pune", fill=(60, 60, 60))

    # Table Header
    draw.rectangle([(50, 220), (850, 250)], fill=(230, 230, 225))
    draw.text((60, 228), "Service Description", fill=(20, 20, 20))
    draw.text((480, 228), "Shipments", fill=(20, 20, 20))
    draw.text((600, 228), "Rate ($)", fill=(20, 20, 20))
    draw.text((730, 228), "Amount ($)", fill=(20, 20, 20))

    rows = [
        ("Air Cargo Priority Freight (500kg)", "1", "1250.00", "1250.00"),
        ("Customs Clearance & Documentation", "1", "300.00", "300.00"),
        ("Temperature-Controlled Transit Surcharge", "2", "120.00", "240.00"),
        ("Local Hub Delivery & Warehousing", "1", "150.00", "150.00")
    ]

    y = 270
    for desc, qty, rate, amt in rows:
        draw.text((60, y), desc, fill=(30, 30, 30))
        draw.text((500, y), qty, fill=(30, 30, 30))
        draw.text((610, y), rate, fill=(30, 30, 30))
        draw.text((740, y), amt, fill=(30, 30, 30))
        draw.line([(50, y + 25), (850, y + 25)], fill=(220, 220, 220), width=1)
        y += 40

    y += 20
    draw.text((550, y), "Subtotal: $ 1940.00", fill=(30, 30, 30))
    y += 30
    draw.text((550, y), "Tax Amount (10%): $ 194.00", fill=(30, 30, 30))
    y += 30
    draw.text((550, y), "Grand Total: $ 2134.00", fill=(10, 10, 10))

    # Add slight scan grain/noise for realism
    img = img.filter(ImageFilter.SMOOTH_MORE)
    img.save(output_path, "PNG")

def create_mobile_photo_receipt(output_path: Path):
    """Category 3: Cropped mobile photo of receipt / invoice (JPG)"""
    img = Image.new("RGB", (700, 950), color=(252, 250, 245))
    draw = ImageDraw.Draw(img)

    draw.text((220, 50), "CORNER MART & PROVISIONS", fill=(20, 20, 20))
    draw.text((240, 75), "Retail Store # 410, Sector 14", fill=(50, 50, 50))
    draw.text((230, 95), "GSTIN: 07AABCS9123D1ZX", fill=(50, 50, 50))

    draw.line([(60, 130), (640, 130)], fill=(120, 120, 120), width=2)

    draw.text((70, 150), "Bill No: CMR-8391", fill=(30, 30, 30))
    draw.text((70, 175), "Invoice Date: 2026-10-18", fill=(30, 30, 30))

    draw.line([(60, 210), (640, 210)], fill=(180, 180, 180), width=1)

    items = [
        ("Office Paper Reams A4 (Box of 5)", "2", "350.00", "700.00"),
        ("Ballpoint Pens Blue (Pack of 20)", "3", "120.00", "360.00"),
        ("Sticky Notes & Highlighter Set", "4", "85.00", "340.00"),
        ("Heavy Duty Stapler & Staples", "1", "250.00", "250.00")
    ]

    y = 230
    for name, qty, price, line_tot in items:
        draw.text((70, y), name, fill=(20, 20, 20))
        draw.text((450, y), f"{qty} x {price}", fill=(40, 40, 40))
        draw.text((560, y), line_tot, fill=(20, 20, 20))
        y += 35

    draw.line([(60, y + 10), (640, y + 10)], fill=(140, 140, 140), width=1)
    y += 25
    draw.text((400, y), "Subtotal: 1650.00", fill=(30, 30, 30))
    y += 25
    draw.text((400, y), "Tax (5%): 82.50", fill=(30, 30, 30))
    y += 25
    draw.text((400, y), "Discount: 50.00", fill=(30, 30, 30))
    y += 30
    draw.text((400, y), "Grand Total: INR 1682.50", fill=(10, 10, 10))

    img.save(output_path, "JPEG", quality=92)

def generate_all_samples(force: bool = False):
    """Generates all 6 sample documents into app/samples if missing (or when force=True)."""
    sample_files = {
        "sample_1_digital_techcorp.pdf": create_digital_invoice_pdf,
        "sample_2_scanned_apollo.png": create_scanned_invoice_image,
        "sample_3_mobile_corner_mart.jpg": create_mobile_photo_receipt,
        "sample_4_table_apex_hardware.pdf": create_table_items_invoice_pdf,
        "sample_5_missing_tax_freelance.pdf": create_missing_tax_invoice_pdf,
        "sample_6_multipage_bharat_logistics.pdf": create_multipage_invoice_pdf,
    }

    results = []
    for filename, func in sample_files.items():
        out_path = SAMPLES_DIR / filename
        if force or not out_path.exists():
            func(out_path)
        results.append({
            "filename": filename,
            "path": str(out_path),
            "size": out_path.stat().st_size
        })
    return results

if __name__ == "__main__":
    generated = generate_all_samples()
    print(f"Generated {len(generated)} sample documents successfully.")
