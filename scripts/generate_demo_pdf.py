"""Generate a synthetic policy PDF with optional visual chart, standard library only."""
import argparse
from pathlib import Path

def text(x,y,content,size=12):
    content=content.replace("\\","\\\\").replace("(","\\(").replace(")","\\)")
    return f"BT /F1 {size} Tf 1 0 0 1 {x} {y} Tm ({content}) Tj ET\n"

def main(path, visual=False):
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
    if visual:
        # An original vector chart, not an image of a pre-existing dashboard.
        p3=text(72,730,"Acme fulfillment performance",20)+text(72,700,"On-time delivery by month (synthetic example)",12)
        p3+="0.74 0.78 0.82 RG 72 385 m 480 385 l S 72 385 m 72 675 l S\n"
        for y,value in [(385,0),(457.5,25),(530,50),(602.5,75),(675,100)]:
            p3+=f"0.88 0.90 0.93 RG 72 {y} m 480 {y} l S\n"+text(36,y-4,str(value),10)
        for i,(month,value) in enumerate([("January",92),("February",96),("March",89)]):
            x=116+i*130;h=value*2.9
            p3+=f"0.27 0.37 0.68 rg {x} 385 70 {h} re f\n0 0 0 rg\n"+text(x+14,385+h+9,f"{value}%",12)+text(x+5,361,month,11)
        p3+=text(72,325,"Higher bars indicate a greater percentage of on-time deliveries.",11)
        objects[1]=b"<< /Type /Pages /Kids [3 0 R 4 0 R 8 0 R] /Count 3 >>"
        objects.extend([b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 9 0 R >>",stream(p3)])
    output=bytearray(b"%PDF-1.4\n");offsets=[0]
    for i,o in enumerate(objects,1):
        offsets.append(len(output));output+=f"{i} 0 obj\n".encode()+o+b"\nendobj\n"
    start=len(output)
    output+=f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode()
    for off in offsets[1:]:output+=f"{off:010} 00000 n \n".encode()
    output+=f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(output)
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",type=Path)
    parser.add_argument("--visual",action="store_true",help="Include a synthetic bar chart on page three")
    args=parser.parse_args()
    main(args.path,args.visual)
