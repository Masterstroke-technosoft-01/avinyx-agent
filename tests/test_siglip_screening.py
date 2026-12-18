import torch
from transformers import SiglipVisionConfig, SiglipVisionModel

from app.services import siglip_screening as scr
from app.services import siglip_shared as ss


def _tiny(seed):
    torch.manual_seed(seed)
    cfg = SiglipVisionConfig(hidden_size=32, intermediate_size=64, num_hidden_layers=4, num_attention_heads=4,
                             image_size=32, patch_size=8)
    return SiglipVisionModel(cfg).eval()


def _fresh_registry(monkeypatch):
    monkeypatch.setattr(ss, "_shared", {})
    monkeypatch.setattr(ss, "_users", {})
    monkeypatch.setattr(ss, "_keys", {})
    ss.clear_cache()


def test_identical_layers_are_shared_and_answers_do_not_change(monkeypatch):
    _fresh_registry(monkeypatch)
    a, b = _tiny(0), _tiny(1)
    # b = a fine-tuned on its top 2 layers only: copy a's embeddings and first 2 layers
    b.embeddings.load_state_dict(a.embeddings.state_dict())
    for i in range(2):
        b.encoder.layers[i].load_state_dict(a.encoder.layers[i].state_dict())
    x = torch.randn(2, 3, 32, 32)
    with torch.no_grad():
        want_a, want_b = a(pixel_values=x).pooler_output, b(pixel_values=x).pooler_output

    sd = lambda m: {f"enc.{k}": v for k, v in m.state_dict().items()}  # noqa: E731
    assert ss.share_identical_layers(a, sd(a), "tiny") == 0
    assert ss.share_identical_layers(b, sd(b), "tiny") == 3  # embeddings + 2 layers
    assert b.embeddings is a.embeddings and b.encoder.layers[1] is a.encoder.layers[1]
    assert b.encoder.layers[2] is not a.encoder.layers[2]
    assert ss._shared_prefix(a) == 2 and ss._shared_prefix(b) == 2
    assert ss.prefix_fingerprint(a) == ss.prefix_fingerprint(b) != ""

    assert torch.equal(ss.encode(a, x), want_a)
    assert torch.equal(ss.encode(b, x), want_b)  # second call reuses the cached shared layers
    assert len(ss._prefix_cache) == 1


def test_no_sharing_without_a_second_model(monkeypatch):
    _fresh_registry(monkeypatch)
    a = _tiny(0)
    ss.share_identical_layers(a, {f"enc.{k}": v for k, v in a.state_dict().items()}, "tiny")
    assert ss.prefix_hidden(a, torch.randn(1, 3, 32, 32)) == (None, -1)
    assert ss.prefix_fingerprint(a) == ""


class _FakeFeatures:
    def __init__(self, fingerprint="fp", fail=False):
        self.fingerprint, self.fail = fingerprint, fail

    def __call__(self, img):
        if self.fail:
            raise RuntimeError("boom")
        return torch.zeros(4), self.fingerprint


def _state(enabled=True, threshold=0.5, bias=-5.0):
    return dict(prefix_fingerprint="fp", mean=torch.zeros(4), std=torch.ones(4), weight=torch.zeros(1, 4),
                bias=torch.tensor([bias]), targets={"garbage": dict(index=0, threshold=threshold, enabled=enabled)})


def test_screening_skips_only_when_sure(monkeypatch):
    monkeypatch.setattr(scr, "features", _FakeFeatures())
    monkeypatch.setattr(scr, "_state", _state(bias=-5.0))  # score ~0.007 < 0.5 -> skip
    assert scr.can_skip("garbage", object()) is True
    monkeypatch.setattr(scr, "_state", _state(bias=5.0))  # score ~0.99 -> run the classifier
    assert scr.can_skip("garbage", object()) is False


def test_screening_falls_back_to_the_full_check(monkeypatch):
    img = object()
    monkeypatch.setattr(scr, "features", _FakeFeatures())
    monkeypatch.setattr(scr, "_state", False)  # no screener file
    assert scr.can_skip("garbage", img) is False
    monkeypatch.setattr(scr, "_state", _state(enabled=False))  # target failed its test when built
    assert scr.can_skip("garbage", img) is False
    monkeypatch.setattr(scr, "_state", _state())
    assert scr.can_skip("burst", img) is False  # target not in the file
    assert scr.can_skip("garbage", None) is False
    monkeypatch.setattr(scr, "features", _FakeFeatures(fingerprint="other"))  # models changed since the build
    assert scr.can_skip("garbage", img) is False
    monkeypatch.setattr(scr, "features", _FakeFeatures(fail=True))
    assert scr.can_skip("garbage", img) is False
    monkeypatch.setattr(scr, "features", lambda img: None)
    assert scr.can_skip("garbage", img) is False


def test_screening_can_be_switched_off(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(scr, "features", _FakeFeatures())
    monkeypatch.setattr(scr, "_state", _state(bias=-5.0))
    monkeypatch.setattr(settings, "SIGLIP_SCREENING", False)
    assert scr.can_skip("garbage", object()) is False
