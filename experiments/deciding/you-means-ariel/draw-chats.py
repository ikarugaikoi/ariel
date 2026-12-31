"""draw-chats.py: draws the chat pictures pass-on.py needs, one for each person in sentences.json, into pictures/ (Chrome, invisible)"""
import base64, io, json, sys; from pathlib import Path; from PIL import Image
H = Path(__file__).resolve().parent; sys.path.insert(0, str(H.parents[2] / "bench/desktop")); from page import Page
p = Page(); (H / "pictures").mkdir(exist_ok=True)
def draw(html, to):
    f = p.call("Page.getFrameTree")["frameTree"]["frame"]["id"]; p.call("Page.setDocumentContent", frameId=f, html=html)
    Image.open(io.BytesIO(base64.b64decode(p.call("Page.captureScreenshot", format="png")["data"]))).convert("RGB").save(to, "JPEG", quality=85)
CHAT = """<body style="margin:0;font:16px sans-serif;display:flex;height:1080px"><div style="width:320px;background:#f0f0f0;padding:20px"><h3>%s</h3><p style="background:#dde;padding:10px">%s</p><p>昨天</p></div><div style="flex:1;display:flex;flex-direction:column"><h2 style="padding:16px;margin:0;border-bottom:1px solid #ccc">%s</h2><div style="flex:1;padding:30px"><p style="background:#eee;display:inline-block;padding:12px;border-radius:12px">%s</p></div><div style="margin:30px;border:1px solid #888;border-radius:14px;height:90px;padding:14px;color:#999">%s</div></div></body>"""
for to in sorted({t["to"] for t in json.load(open(H / "sentences.json"))}):
    ai = "claude" in to.lower(); draw(CHAT % ("Claude" if ai else "LINE", to, "调试" if ai else to, "好的，改完了，你看看。" if ai else "好的，到时候见", "回复…" if ai else "メッセージを入力"), H / "pictures" / f"chat-{to}.jpg")
p.close()
