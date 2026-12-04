"""AI speech enhancement with DeepFilterNet3 (open-source, Apache-2.0 / MIT).

Usage: python3 denoise_df3.py <in.wav> <out.wav> <model_dir> [atten_lim_db]

model_dir holds config.ini + model.safetensors (Hugging Face mirror of the
official DeepFilterNet3 weights). atten_lim_db caps how much noise is removed
(default 18 dB) so the voice keeps its natural room tone and never sounds
"over-processed".
"""
import os
import shutil
import sys
import tempfile
import types

import numpy as np
import soundfile as sf
import torch

# DeepFilterNet only needs torchaudio for file I/O (df.io); we read/write with
# soundfile instead, so stub that module out.
_io = types.ModuleType("df.io")
_io.load_audio = _io.save_audio = _io.resample = None
sys.modules["df.io"] = _io

from df.enhance import enhance, init_df  # noqa: E402
from safetensors.torch import load_file

src, dst, model_dir = sys.argv[1:4]
atten = float(sys.argv[4]) if len(sys.argv) > 4 else 18.0

tmp = tempfile.mkdtemp()
shutil.copy(os.path.join(model_dir, "config.ini"), tmp)
os.makedirs(os.path.join(tmp, "checkpoints"))
model, df_state, _ = init_df(tmp, epoch="none", log_level="ERROR")
sd = load_file(os.path.join(model_dir, "model.safetensors"))
missing, unexpected = model.load_state_dict(sd, strict=False)
assert not [k for k in missing if "erb_fb" not in k and "erb_inv" not in k], missing
model.eval()

x, sr = sf.read(src, always_2d=True, dtype="float32")
assert sr == df_state.sr(), f"resample input to {df_state.sr()} Hz first"
audio = torch.from_numpy(x.mean(1, keepdims=True).T.copy())
with torch.no_grad():
    out = enhance(model, df_state, audio, atten_lim_db=atten)
sf.write(dst, out.squeeze(0).numpy().astype(np.float32), sr, subtype="FLOAT")
print("ok", dst, "missing", missing, "unexpected", unexpected)
