"""Write three synthetic invoices into a local directory or the volume inbox."""
import sys
from pathlib import Path
import pymupdf

def main(root: Path):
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

if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv)>1 else Path("data/invoices"))
