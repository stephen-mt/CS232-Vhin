"""Write synthetic business documents into a local directory or volume inbox."""
from pathlib import Path
import pymupdf

def main(root: Path, mixed=False):
    root.mkdir(parents=True, exist_ok=True)
    rows = [
        ("DEMO-001", "Northwind Supplies", "1,250.50", "2027-01-15"),
        ("DEMO-002", "Contoso Logistics", "500.00", "2027-01-20"),
        ("DEMO-003", "Fabrikam Services", None, "2027-01-25"),
    ]
    for number, supplier, total, due in rows:
        path = root / f"vhin-invoice-{number.lower()}.pdf"
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            page.insert_text((55, 72), "INVOICE", fontsize=26, color=(0.13, 0.23, 0.29))
            page.insert_text((55, 105), "Synthetic example - not a payable invoice", fontsize=10)
            page.draw_line((55, 125), (530, 125), color=(0.7, 0.76, 0.78))
            for i, line in enumerate((f"Invoice ID: {number}", f"Supplier: {supplier}",
                                       f"Payment due date: {due}", "Currency: USD",
                                       f"Invoice total: {total}" if total else "Invoice total: not available")):
                page.insert_text((55, 165 + 32*i), line, fontsize=14)
            try:
                with path.open("xb") as handle:
                    handle.write(pdf.tobytes())
                print(path)
            except FileExistsError:
                print(f"Preserved existing file: {path}")

    if mixed:
        # A scanned agreement deliberately has no selectable text layer.
        samples = [
            ("vhin-agreement-scan.pdf", "SERVICE AGREEMENT", [
                "Agreement ID: AGR-001", "Customer: Northwind Supplies",
                "Provider: Contoso Logistics", "Renewal date: 2027-11-30",
                "Annual fee: 12,000.00 USD", "Signed by both parties"], True),
            ("vhin-claim.pdf", "INSURANCE CLAIM", [
                "Claim ID: CLM-001", "Policy ID: POL-107",
                "Incident date: 2026-12-20", "Requested reimbursement: 850.00 USD",
                "Status: Submitted"], False),
            ("vhin-cover.pdf", "DOCUMENT COVER SHEET", [
                "Internal correspondence", "See attached documents for details."], False),
        ]
        for filename, heading, lines, scanned in samples:
            path = root / filename
            if path.exists():
                print(f"Preserved existing file: {path}")
                continue
            with pymupdf.open() as pdf:
                page = pdf.new_page()
                page.insert_text((55,72),heading,fontsize=25)
                page.insert_text((55,105),"Synthetic example - no real customer data",fontsize=10)
                for i,line in enumerate(lines):
                    page.insert_text((55,150+32*i),line,fontsize=15)
                if scanned:
                    pix=page.get_pixmap(matrix=pymupdf.Matrix(2,2))
                    with pymupdf.open() as raster:
                        raster.new_page(width=page.rect.width,height=page.rect.height).insert_image(page.rect,pixmap=pix)
                        data=raster.tobytes()
                else:
                    data=pdf.tobytes()
                try:
                    with path.open("xb") as handle:handle.write(data)
                    print(path)
                except FileExistsError:
                    print(f"Preserved existing file: {path}")


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path,nargs="?",default=Path("data/invoices"))
    parser.add_argument("--mixed",action="store_true")
    args=parser.parse_args()
    main(args.root,args.mixed)
