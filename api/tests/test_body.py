import pytest

from app.body.fit import fit
from app.body.model import get_body

from .synthetic import render

CASES = [
    ("female", 1.65, {"weight": 0.75, "measure-hips-circ-incr": 0.6, "measure-waist-circ-incr": 0.3}),
    ("male", 1.80, {"weight": 0.35, "muscle": 0.8, "measure-bust-circ-incr": 0.5}),
]


@pytest.mark.parametrize("sex,stature,change", CASES)
def test_recupera_medidas_de_corpo_conhecido(sex, stature, change):
    body = get_body(sex)
    truth = {**body.defaults(), **change}
    expected = body.measurements(truth, stature)
    result = fit(sex, stature, render(sex, truth, stature, "front"), render(sex, truth, stature, "side"))
    got = {k: m["value"] for k, m in result["measurements"].items()}
    errors = {k: round(abs(got[k] - expected[k]) * 100, 1) for k in ("chest", "waist", "hips")}
    print(sex, "erro em cm:", errors, "esperado:", {k: round(expected[k] * 100, 1) for k in errors})
    assert max(errors.values()) < 4.0, errors


@pytest.mark.parametrize("sex", ["female", "male"])
def test_medidas_plausiveis_para_adulto(sex):
    body = get_body(sex)
    m = body.measurements(body.defaults(), 1.70)
    print(sex, {k: round(v, 3) for k, v in m.items()})
    assert 0.70 < m["chest"] < 1.15
    assert 0.55 < m["waist"] < 1.00
    assert 0.75 < m["hips"] < 1.20
    assert 0.40 < m["thigh"] < 0.70
    assert 0.28 < m["neck"] < 0.45
    assert 0.65 < m["inseam"] < 0.90
    assert 0.28 < m["shoulder_width"] < 0.45
    assert 0.45 < m["arm_length"] < 0.70


def test_roupa_larga_desconta_folga_e_avisa():
    sex, stature, change = CASES[1]
    truth = {**get_body(sex).defaults(), **change}
    front, side = render(sex, truth, stature, "front"), render(sex, truth, stature, "side")
    tight = fit(sex, stature, front, side)
    loose = fit(sex, stature, front, side, top_fit="larga", bottom_fit="larga")
    for name in ("chest", "waist", "hips"):
        assert loose["measurements"][name]["value"] < tight["measurements"][name]["value"], name
    assert loose["confidence"] != "boa"
    assert any("larga" in w for w in loose["warnings"])
