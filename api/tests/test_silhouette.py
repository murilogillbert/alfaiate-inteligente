import numpy as np

from app.body import silhouette


def person(arms_free: bool):
    """Tronco central e dois braços, separados ou encostados."""
    mask = np.zeros((100, 100), dtype=bool)
    mask[:, 40:60] = True
    mask[:, 30:36] = True
    mask[:, 64:70] = True
    if not arms_free:
        mask[:, 36:64] = True
    return mask


def test_largura_na_axila_so_vale_com_os_bracos_soltos():
    levels = {"chest": 0.7}
    assert silhouette.widths(person(True), 50, levels, ("chest",)) == {"chest": 0.2}
    assert silhouette.widths(person(False), 50, levels, ("chest",)) == {}


def test_formula_so_entra_quando_ha_peso():
    from app.body import prior

    measures = {"chest": 2.0, "waist": 2.0, "hips": 2.0, "thigh": 2.0, "neck": 0.4}
    assert prior.blend(measures, "male", 1.75, None) == measures
    blended = prior.blend(measures, "male", 1.75, 75)
    assert blended["chest"] < 2.0 and blended["neck"] == 0.4
