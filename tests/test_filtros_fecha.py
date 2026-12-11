"""Pruebas del filtro por rango de fechas (unidad + interfaz con AppTest)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from lib.data import apply_filters, load_config, load_tables, normalizar_rango_fechas

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app.py")

BASE = dict(
    dispositivos=None,
    periodos=None,
    especies=None,
    gremios=None,
    iucn=None,
    solo_validadas=False,
    confidence_min=None,
)


@pytest.fixture(scope="module")
def det() -> pd.DataFrame:
    d, _ = load_tables(load_config())
    return d


# ---------------------------------------------------------------- unidad
def test_sin_rango_no_cambia_nada(det):
    assert len(apply_filters(det, **BASE)) == len(det)
    assert len(apply_filters(det, **BASE, fecha_inicio=None, fecha_fin=None)) == len(det)


def test_rango_inclusivo(det):
    out = apply_filters(det, **BASE, fecha_inicio=date(2025, 7, 25), fecha_fin=date(2025, 7, 27))
    dias = set(out["fecha"].dt.date)
    assert dias == {date(2025, 7, 25), date(2025, 7, 26), date(2025, 7, 27)}
    esperado = det["fecha"].dt.date.between(date(2025, 7, 25), date(2025, 7, 27)).sum()
    assert len(out) == esperado


def test_un_solo_dia_y_solo_un_extremo(det):
    un_dia = apply_filters(det, **BASE, fecha_inicio=date(2025, 8, 1), fecha_fin=date(2025, 8, 1))
    assert set(un_dia["fecha"].dt.date) == {date(2025, 8, 1)}
    desde = apply_filters(det, **BASE, fecha_inicio="2025-08-04")
    assert desde["fecha"].min() == pd.Timestamp("2025-08-04")
    hasta = apply_filters(det, **BASE, fecha_fin="2025-07-25")
    assert hasta["fecha"].max() == pd.Timestamp("2025-07-25")
    assert len(desde) == (det["fecha"] >= pd.Timestamp("2025-08-04")).sum()
    assert len(hasta) == (det["fecha"] <= pd.Timestamp("2025-07-25")).sum()


def test_rango_se_combina_con_otros_filtros(det):
    args = dict(BASE, dispositivos=["AM001"], solo_validadas=True)
    sin_fecha = apply_filters(det, **args)
    con_fecha = apply_filters(det, **args, fecha_inicio=date(2025, 7, 24), fecha_fin=date(2025, 7, 26))
    assert set(con_fecha["dispositivo"]) <= {"AM001"}
    assert (con_fecha["valid"] == 1).all()
    assert len(con_fecha) == (sin_fecha["fecha"].dt.date <= date(2025, 7, 26)).sum()


def test_no_modifica_columnas(det):
    out = apply_filters(det, **BASE, fecha_inicio=date(2025, 7, 24), fecha_fin=date(2025, 7, 30))
    assert list(out.columns) == list(det.columns)


@pytest.mark.parametrize(
    "seleccion, esperado",
    [
        ((date(2025, 7, 24), date(2025, 8, 6)), (date(2025, 7, 24), date(2025, 8, 6))),
        ((date(2025, 7, 28),), (date(2025, 7, 28), date(2025, 7, 28))),  # falta elegir la segunda fecha
        ([date(2025, 7, 28)], (date(2025, 7, 28), date(2025, 7, 28))),
        ((), (None, None)),
        (None, (None, None)),
        (date(2025, 7, 30), (date(2025, 7, 30), date(2025, 7, 30))),
        ((date(2025, 8, 2), date(2025, 7, 30)), (date(2025, 7, 30), date(2025, 8, 2))),
    ],
)
def test_normalizar_rango_fechas(seleccion, esperado):
    assert normalizar_rango_fechas(seleccion) == esperado


# ---------------------------------------------------------------- interfaz
def _conteo_sidebar(at) -> int:
    txt = next(str(m.value) for m in at.sidebar.markdown if "detecciones con este filtro" in str(m.value))
    return int(txt.split("**")[1].replace(" ", ""))


def _rango(at):
    return next(d for d in at.sidebar.date_input if d.label == "Rango de fechas")


def test_app_muestra_rango_por_defecto(det):
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception, at.exception
    r = _rango(at)
    assert tuple(r.value) == (date(2025, 7, 24), date(2025, 8, 6))
    solo_val = det[det["valid"] == 1]
    assert _conteo_sidebar(at) == len(solo_val)
    etiquetas = [m.label for m in at.sidebar.multiselect]
    assert etiquetas[:2] == ["Grabadora", "Periodo del día"]


def test_app_filtra_por_rango(det):
    at = AppTest.from_file(APP, default_timeout=120).run()
    _rango(at).set_value((date(2025, 7, 25), date(2025, 7, 27))).run()
    assert not at.exception, at.exception
    esperado = det[(det["valid"] == 1) & det["fecha"].dt.date.between(date(2025, 7, 25), date(2025, 7, 27))]
    assert _conteo_sidebar(at) == len(esperado)


def test_app_seleccion_parcial_no_falla(det):
    at = AppTest.from_file(APP, default_timeout=120).run()
    _rango(at).set_value((date(2025, 7, 29),)).run()
    assert not at.exception, at.exception
    esperado = det[(det["valid"] == 1) & (det["fecha"].dt.date == date(2025, 7, 29))]
    assert _conteo_sidebar(at) == len(esperado)
    # y luego completar el rango
    _rango(at).set_value((date(2025, 7, 29), date(2025, 7, 31))).run()
    assert not at.exception, at.exception
    esperado = det[(det["valid"] == 1) & det["fecha"].dt.date.between(date(2025, 7, 29), date(2025, 7, 31))]
    assert _conteo_sidebar(at) == len(esperado)
