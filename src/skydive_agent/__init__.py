# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""Ariel's brain."""
import os

# ONNX Runtime (it finds speech in the sound and tells whose voice it is) sends usage statistics to Microsoft unless this
# is set before it is loaded: the model's name, the hardware, errors. With a local model nothing is to leave the Mac.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
