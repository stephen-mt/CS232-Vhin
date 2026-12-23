"""Generate the original two-page synthetic policy fixture, standard library only."""
import sys
from pathlib import Path

def text(x,y,content,size=12):
    content=content.replace("\\","\\\\").replace("(","\\(").replace(")","\\)")
    return f"BT /F1 {size} Tf 1 0 0 1 {x} {y} Tm ({content}) Tj ET\n"

def main(path):
    p1=text(72,730,"Acme retail returns policy",20)+text(72,690,"Customers may return unopened items within 30 days.")+text(72,670,"Refunds require the original order identifier.")
    p2=text(72,730,"Acme service levels",20)
    for y in (695,665,635,605):p2+=f"72 {y} m 440 {y} l S\n"
    for x in (72,256,440):p2+=f"{x} 605 m {x} 695 l S\n"
    for y,a,b in [(675,"Channel","Return window"),(645,"Online","30 days"),(615,"Store","14 days")]:
        p2+=text(84,y,a)+text(268,y,b)
    def stream(s):
        data=s.encode("ascii")
        return f"<< /Length {len(data)} >>\nstream\n".encode()+data+b"endstream"
    objects=[b"<< /Type /Catalog /Pages 2 0 R >>",b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 7 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",stream(p1),stream(p2)]
    output=bytearray(b"%PDF-1.4\n");offsets=[0]
    for i,o in enumerate(objects,1):
        offsets.append(len(output));output+=f"{i} 0 obj\n".encode()+o+b"\nendobj\n"
    start=len(output)
    output+=f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode()
    for off in offsets[1:]:output+=f"{off:010} 00000 n \n".encode()
    output+=f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(output)
if __name__=="__main__":main(Path(sys.argv[1]))
