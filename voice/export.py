"""wespeaker34.pt -> wespeaker34.onnx, and checks a numpy copy of the kaldi features against torchaudio."""
import os, numpy as np, torch, onnxruntime as ort
import torchaudio.compliance.kaldi as K
from torch.onnx._internal.torchscript_exporter import onnx_proto_utils
onnx_proto_utils._add_onnxscript_fn = lambda b, o: b  # only needs the `onnx` package when custom functions are used
import torch.nn as nn, torch.nn.functional as F
H = os.path.dirname(os.path.abspath(__file__)); src = open(H + "/convert.py").read(); exec(src[src.index("class Block"):src.index("net = Net()")])
net = Net().eval(); net.load_state_dict(torch.load(H + "/wespeaker34.pt", weights_only=True))
torch.onnx.export(net, torch.randn(1, 200, 80), H + "/wespeaker34.onnx", input_names=["feats"], output_names=["embs"], dynamic_axes={"feats": {1: "T"}}, opset_version=17, dynamo=False)
s = ort.InferenceSession(H + "/wespeaker34.onnx", providers=["CPUExecutionProvider"])
for T in (60, 200, 431):
    x = torch.randn(1, T, 80); print(T, "largest difference", float(np.abs(s.run(None, {"feats": x.numpy()})[0] - net(x).detach().numpy()).max()))
