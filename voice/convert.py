"""WeSpeaker ResNet34-LM (pyannote's copy on Hugging Face) -> wespeaker34.pt. Takes only the tensors out of the checkpoint."""
import glob, os, sys, types
import torch, torch.nn as nn, torch.nn.functional as F
p = glob.glob(os.path.expanduser("~/.cache/huggingface/hub/models--pyannote--wespeaker-voxceleb-resnet34-LM/snapshots/*/pytorch_model.bin"))[0]
class Inert:  # stands in for every foreign class in the file; does nothing
    def __init__(self, *a, **k): pass
    def __setstate__(self, s): pass
names = torch.serialization.get_unsafe_globals_in_checkpoint(p); print("foreign classes:", names)
safe = []
for full in names:
    mod, _, cls = full.rpartition(".")
    parts = mod.split(".")
    for i in range(1, len(parts) + 1):
        sys.modules.setdefault(".".join(parts[:i]), types.ModuleType(".".join(parts[:i])))
    c = type(cls, (Inert,), {"__module__": mod}); setattr(sys.modules[mod], cls, c); safe.append((c, full))
with torch.serialization.safe_globals(safe):
    d = torch.load(p, map_location="cpu", weights_only=True)
s = {k.removeprefix("resnet."): v for k, v in d["state_dict"].items()}
class Block(nn.Module):
    def __init__(s, i, o, st):
        super().__init__(); s.conv1 = nn.Conv2d(i, o, 3, st, 1, bias=False); s.bn1 = nn.BatchNorm2d(o); s.conv2 = nn.Conv2d(o, o, 3, 1, 1, bias=False); s.bn2 = nn.BatchNorm2d(o)
        s.shortcut = nn.Sequential(nn.Conv2d(i, o, 1, st, bias=False), nn.BatchNorm2d(o)) if st != 1 or i != o else nn.Sequential()
    def forward(s, x): return F.relu(s.bn2(s.conv2(F.relu(s.bn1(s.conv1(x))))) + s.shortcut(x))
class Net(nn.Module):
    def __init__(s):
        super().__init__(); s.conv1 = nn.Conv2d(1, 32, 3, 1, 1, bias=False); s.bn1 = nn.BatchNorm2d(32); i = 32
        for n, (o, k, st) in enumerate(((32, 3, 1), (64, 4, 2), (128, 6, 2), (256, 3, 2)), 1):
            s.add_module(f"layer{n}", nn.Sequential(*[Block(i if j == 0 else o, o, st if j == 0 else 1) for j in range(k)])); i = o
        s.seg_1 = nn.Linear(256 * 10 * 2, 256)
    def forward(s, x):  # batch x frames x 80
        x = F.relu(s.bn1(s.conv1(x.permute(0, 2, 1).unsqueeze(1))))
        x = s.layer4(s.layer3(s.layer2(s.layer1(x)))).flatten(1, 2)
        m = x.mean(-1); v = ((x - m.unsqueeze(-1)) ** 2).sum(-1) / (x.shape[-1] - 1)
        return s.seg_1(torch.cat((m, torch.sqrt(v + 1e-7)), 1))
net = Net().eval(); r = net.load_state_dict(s, strict=False); print("missing", [k for k in r.missing_keys if "num_batches" not in k], "unused", r.unexpected_keys[:5])
try:
    torch.onnx.export(net, torch.randn(1, 200, 80), "wespeaker34.onnx", input_names=["feats"], output_names=["embs"], dynamic_axes={"feats": {1: "T"}}, opset_version=17, dynamo=False)
    print("onnx", os.path.getsize("wespeaker34.onnx"))
except Exception as e:
    print("onnx export:", type(e).__name__, str(e)[:150]); torch.save(net.state_dict(), "wespeaker34.pt")
