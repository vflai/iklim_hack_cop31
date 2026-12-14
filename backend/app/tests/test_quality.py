import json
import numpy as np
import pytest
from app import config as C, grid as G, copernicus as cp, features as F, dataset as D, scenario
from app.models import common as M, landcover, lst as m2, attribution, forecast


def test_buffer_ayrik_ve_kasa_disarida():
    fold, bx, by = M.spatial_folds()
    for f in range(5):
        tr, te = M.train_test_masks(fold, bx, by, f)
        assert not (tr & te).any()
        from scipy import ndimage as ndi
        d = ndi.distance_transform_edt(~te) * 30
        assert d[tr].min() > 1000
    assert M.dev_mask().sum() < G.H30 * G.W30
    with pytest.raises(AssertionError):
        M.assert_no_vault(M.vault_mask().ravel())


def test_kota_limitte_durur(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "QUOTA_FILE", tmp_path / "q.json")
    cp.new_run()
    cp.count(limit=2); cp.count(limit=2)
    with pytest.raises(cp.QuotaExceeded):
        cp.count(limit=2)


def test_ozellikler_gelecekten_bagimsiz():
    assert "lst" not in " ".join(F.NAMES)
    assert "t2m" in F.NAMES  # ERA5 yalnizca ilgili yilin yaz ortalamasi


def test_etiket_karistirinca_skor_duser():
    import lightgbm as lgb
    X = landcover.features(2021); y = landcover.labels(); ok = np.isfinite(X).all(1)
    rng = np.random.RandomState(0); i = rng.choice(np.flatnonzero(ok), 20000, replace=False)
    ys = rng.permutation(y[i]); h = 10000
    m = lgb.train(landcover.PARAMS, lgb.Dataset(X[i[:h]], ys[:h]), 60)
    acc = (m.predict(X[i[h:]]).argmax(1) == ys[h:]).mean()
    base = np.bincount(y[i]).max() / len(i)
    assert acc < base + 0.03


def test_perturbasyon_az_etkiler():
    P = landcover.predict_year(2025).astype("float32"); ix = F.base_indices(2025)
    X = np.nan_to_num(F.matrix(P, ix, D.era(2025)))[::20]
    p0 = m2.predict(X)
    rng = np.random.RandomState(1)
    Xn = X * (1 + rng.normal(0, 0.02, X.shape))
    assert np.abs(m2.predict(Xn) - p0).mean() < 0.3


def test_senaryoda_agac_serinletir_ve_secim_sayisi():
    r = scenario.run(trees=900)
    assert r["dT"].max() <= 0
    assert r["kpi"]["cells"] <= int(np.ceil(900 / (0.2 * 900 / 40)))
    assert r["kpi"]["cost_try"] == pytest.approx(r["kpi"]["trees"] * 2500)


def test_agac_ekleme_kitle_korur():
    P = np.zeros((7, 2, 2), np.float32); P[5] = 0.5; P[4] = 0.5
    ix = {"ndvi": np.zeros((2, 2), np.float32), "ndbi": np.zeros((2, 2), np.float32)}
    mask = np.array([[True, False], [False, False]])
    P2, _ = scenario.apply_trees(P.copy(), ix, mask, 0.2)
    assert P2.sum(0) == pytest.approx(1.0)
    assert P2[0, 0, 0] == pytest.approx(0.2) and P2[5, 0, 0] == pytest.approx(0.3)


def test_m7_toplam_farka_esit():
    r = attribution.explain(2017, 2025)
    assert r["sum_components"] == pytest.approx(r["total"], abs=1e-6)


def test_m5_araligi_sirali():
    f = forecast.bau()
    assert (f[:, 0] <= f[:, 1] + 1e-3).all() and (f[:, 1] <= f[:, 2] + 1e-3).all()


def test_demo_verisi_uretilir(tmp_path):
    import subprocess, sys, os
    env = {**os.environ, "SERINKENT_DATA": str(tmp_path), "SERINKENT_DEMO": "1"}
    r = subprocess.run([sys.executable, "-m", "app.prefetch", "--demo"], env=env, capture_output=True, text=True, cwd=C.ROOT / "backend")
    assert r.returncode == 0, r.stderr[-300:]
    assert len(list((tmp_path / "raw").glob("s2_*.tif"))) == 9 and (tmp_path / "raw" / "DEMO").exists()
