"""draw.py: the pages of cases.json as pictures, pages/<id>-before.jpg, -nearly, -after. Needs Google Chrome; it stays invisible."""
import base64, io, json, sys; from pathlib import Path; from PIL import Image
H = Path(__file__).resolve().parent; sys.path.insert(0, str(H.parents[2] / "bench/desktop")); from page import Page
p = Page(); n = 0; (H / "pages").mkdir(exist_ok=True)
def draw(html, to):
    f = p.call("Page.getFrameTree")["frameTree"]["frame"]["id"]; p.call("Page.setDocumentContent", frameId=f, html=html)
    Image.open(io.BytesIO(base64.b64decode(p.call("Page.captureScreenshot", format="png")["data"]))).convert("RGB").save(to, "JPEG", quality=85)
for t in json.load(open(H / "cases.json")):
    for k in ("before", "nearly", "after"): draw(t[k], H / "pages" / f"{t['id']}-{k}.jpg"); n += 1
p.close(); print(n, "pictures")
