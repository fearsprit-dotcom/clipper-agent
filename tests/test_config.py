from pathlib import Path

from clipper.config import load_glossary, load_machine, load_scoring, load_style

ROOT = Path(__file__).resolve().parents[1]


def test_scoring_weights_sum_to_one():
    s = load_scoring(ROOT / "config" / "scoring.yaml")
    assert abs(sum(s.weights.values()) - 1) < 1e-9
    assert s.weights == {"chat": 0.30, "komentar": 0.15, "replay": 0.15, "audio": 0.10, "konten": 0.30}
    assert (s.window_s, s.lookback_min, s.lookback_max) == (10, 20, 45)
    assert (s.clip_min, s.clip_max, s.top_n) == (20, 60, 5)


def test_machine_example_loads():
    m = load_machine(ROOT / "config" / "machine.example.yaml")
    assert m.encoder in {"h264_qsv", "libx264"}
    assert m.clips == 5 and m.parallel == 1 and m.whisper_model == "small"
    assert m.budgets["transcribe"] == 300


def test_style_safe_zone_defaults():
    st = load_style(ROOT / "config" / "style.yaml")
    assert st.bottom_margin_pct == 0.22
    assert st.right_margin_pct == 0.15
    assert st.outline == 4


def test_glossary_parses_pairs(tmp_path):
    f = tmp_path / "g.txt"
    f.write_text("# komentar\nkodular=Kodular\n\nwa tsap = WhatsApp\n", encoding="utf-8")
    assert load_glossary(f) == {"kodular": "Kodular", "wa tsap": "WhatsApp"}


def test_repo_glossary_loads():
    assert isinstance(load_glossary(ROOT / "config" / "glossary.txt"), dict)
