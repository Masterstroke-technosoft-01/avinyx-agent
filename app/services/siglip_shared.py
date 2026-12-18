"""One shared copy of the SigLIP layers that several classifiers have in common.

The 7 SigLIP classifiers (flood, fire, garbage, pothole, traffic, burst, manhole) were fine-tuned from the same
google/siglip-base model with the lower layers frozen, so those layers hold identical weights in every checkpoint.
`share_identical_layers` swaps each identical layer for one shared module (about 1.4 GB less RAM for 7 models),
and `encode` runs the shared lower layers only once per picture, so the models that check the same picture
reuse that work. Layers are shared only when their weights match byte for byte, so the answers do not change.
"""
import hashlib
import threading
from collections import OrderedDict

import torch

_lock = threading.Lock()
_shared: dict = {}  # (model_id, part name, weight digest) -> module used by every classifier with those weights
_users: dict = {}  # id(shared module) -> number of classifiers using it
_keys: dict = {}  # id(module) -> (model_id, part name, weight digest)
_prefix_cache: "OrderedDict[tuple, torch.Tensor]" = OrderedDict()
_PREFIX_CACHE_SIZE = 16  # pictures; one entry is about 0.6 MB


def _digest(state_dict: dict, prefix: str) -> str:
    h = hashlib.blake2b(digest_size=16)
    for k in sorted(k for k in state_dict if k.startswith(prefix)):
        t = state_dict[k].detach().contiguous().cpu()
        h.update(k[len(prefix):].encode())
        h.update(str(t.dtype).encode())
        h.update(t.view(torch.uint8).numpy().tobytes() if t.numel() else b"")
    return h.hexdigest()


def share_identical_layers(enc, state_dict: dict, model_id: str, key_prefix: str = "enc.") -> int:
    """Replace the embeddings and encoder layers of `enc` (a SiglipVisionModel) with already-loaded modules that
    have the same weights. `state_dict` is the checkpoint the model was loaded from. Returns how many were shared."""
    parts = [("embeddings", enc.embeddings, None)]
    parts += [(f"encoder.layers.{i}", layer, i) for i, layer in enumerate(enc.encoder.layers)]
    shared = 0
    with _lock:
        for name, module, idx in parts:
            key = (model_id, name, _digest(state_dict, f"{key_prefix}{name}."))
            existing = _shared.get(key)
            if existing is None:
                _shared[key] = module
                _users[id(module)] = 1
                _keys[id(module)] = key
                continue
            if idx is None:
                enc.embeddings = existing
            else:
                enc.encoder.layers[idx] = existing
            _users[id(existing)] = _users.get(id(existing), 0) + 1
            shared += 1
    return shared


def _shared_prefix(enc) -> int:
    """How many leading encoder layers (after the embeddings) this classifier shares with another one."""
    if _users.get(id(enc.embeddings), 0) < 2:
        return -1
    n = 0
    for layer in enc.encoder.layers:
        if _users.get(id(layer), 0) < 2:
            break
        n += 1
    return n


@torch.no_grad()
def prefix_hidden(enc, pixel_values: torch.Tensor):
    """Output of the shared lower layers for this picture (cached), and how many encoder layers that covers.
    Returns (None, -1) when this classifier shares no layers with another one."""
    n = _shared_prefix(enc)
    if n < 0:
        return None, -1
    return _run_prefix(enc, pixel_values, n), n


@torch.no_grad()
def encode(enc, pixel_values: torch.Tensor) -> torch.Tensor:
    """Same result as enc(pixel_values=...).pooler_output, reusing the shared lower layers' output when another
    classifier has just run them on the same picture."""
    layers = enc.encoder.layers
    n = _shared_prefix(enc)
    hidden = _run_prefix(enc, pixel_values, n)
    for layer in layers[max(n, 0):]:
        hidden = layer(hidden, None)
    hidden = enc.post_layernorm(hidden)
    return enc.head(hidden)


def _run_prefix(enc, pixel_values: torch.Tensor, n: int) -> torch.Tensor:
    layers = enc.encoder.layers
    hidden = None
    key = None
    if n >= 0:
        key = (
            id(enc.embeddings),
            *(id(layer) for layer in layers[:n]),
            pixel_values.shape,
            hashlib.blake2b(pixel_values.contiguous().numpy().tobytes(), digest_size=16).digest(),
        )
        with _lock:
            hidden = _prefix_cache.get(key)
            if hidden is not None:
                _prefix_cache.move_to_end(key)
    if hidden is None:
        hidden = enc.embeddings(pixel_values)
        for layer in layers[: max(n, 0)]:
            hidden = layer(hidden, None)
        if key is not None:
            with _lock:
                _prefix_cache[key] = hidden
                while len(_prefix_cache) > _PREFIX_CACHE_SIZE:
                    _prefix_cache.popitem(last=False)
    return hidden


def prefix_fingerprint(enc) -> str:
    """Identifies the shared lower layers' weights, so a screener built on other weights is not used."""
    n = _shared_prefix(enc)
    if n < 0:
        return ""
    parts = [enc.embeddings, *enc.encoder.layers[:n]]
    return hashlib.blake2b(repr([_keys.get(id(m)) for m in parts]).encode(), digest_size=16).hexdigest()


def clear_cache() -> None:
    with _lock:
        _prefix_cache.clear()
