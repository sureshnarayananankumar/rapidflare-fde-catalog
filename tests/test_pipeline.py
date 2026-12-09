"""Unit tests for value parsing + golden tests against hand-checked datasheet values.

Run:  PYTHONPATH=src pytest -q
The golden tests need the PDFs in ./datasheets and are skipped otherwise.
"""
from pathlib import Path

import pytest

from catalog_pipeline.normalize import parse
from catalog_pipeline.schema import SCHEMA

ROOT = Path(__file__).resolve().parents[1]
PDFS = ROOT / "datasheets"


@pytest.mark.parametrize("label,raw,expected", [
    ("Power Envelope", "15–60 W", {"power_w_min": 15, "power_w_max": 60}),
    ("Power Envelope", "7.5–15 W", {"power_w_min": 7.5, "power_w_max": 15}),
    ("Power Input", "8–35 V", {"power_input_v_min": 8, "power_input_v_max": 35}),
    ("GPU CUDA Cores", "2,048", {"cuda_cores": 2048}),
    ("Max AI Performance (TOPS)", "1,705 TOPS", {"ai_tops": 1705}),
    ("Min Operating Temp (device)", "-25 °C", {"op_temp_min_c": -25}),
    ("Max Ethernet Speed", "25GbE", {"max_ethernet_gbps": 25}),
    ("PoE", "Yes", {"has_poe": True}),
    ("Weight", "2,700 g", {"weight_g": 2700}),
    ("Dimensions", "106.2 × 150 × 62 mm", {"dims_l_mm": 106.2, "dims_w_mm": 150, "dims_h_mm": 62}),
    ("Certifications", "CE, FCC Class A, UKCA", {"certifications": "CE; FCC Class A; UKCA"}),
])
def test_parse(label, raw, expected):
    assert parse(SCHEMA[label], raw) == expected


needs_pdfs = pytest.mark.skipif(not list(PDFS.glob("*.pdf")), reason="datasheet PDFs not present")


@pytest.fixture(scope="module")
def catalog():
    from catalog_pipeline.build import add_derived, merge
    from catalog_pipeline.extract import extract_document
    from catalog_pipeline.normalize import normalize_document
    values = []
    for pdf in sorted(PDFS.glob("*.pdf")):
        values += normalize_document(extract_document(pdf))[0]
    products, _ = merge(values)
    add_derived(products)
    return products


# Values checked by hand against the PDFs (file, page).
GOLDEN = [
    ("NVIDIA_Jetson_AGX_Orin_64GB", "ai_tops", 275, 1),
    ("NVIDIA_Jetson_AGX_Orin_64GB", "memory_bw_gbps", 204.8, 1),
    ("NVIDIA_Jetson_Orin_NX_16GB", "ai_tops_super", 157, 1),
    ("NVIDIA_Jetson_AGX_Thor_T5000", "fp4_tflops", 2070, 1),
    ("NVIDIA_Jetson_TX2", "lifecycle_status", "EOL", 1),
    ("Neousys_NRU_120S", "poe_ports", 4, 1),
    ("Neousys_NRU_120S", "lifecycle_status", "EOL", 2),          # page 2 of a 2-page sheet
    ("Aetina_AIB_MN33_S1", "ai_tops_super", 117, 2),
    ("Aetina_AIB_MN33_S1", "vibration_rating",                   # value wrapped over two lines in the PDF
     "1 Grms, IEC 60068-2-64, random, 5 ~ 500 Hz, 1 hr/axis", 2),
    ("Vecow_EAC_2100", "gmsl_camera_inputs", 4, 1),
    ("Seeed_Studio_reComputer_Industrial_J2012", "ip_rating", "IP40", 2),
    ("AI_Blox_Blox_MX1010_1", "ip_rating", "IP67", 1),
    ("NVIDIA_Jetson_Orin_Nano_Super_Developer_Kit", "price_usd", 249, 1),  # summary-only fact
]


@needs_pdfs
@pytest.mark.parametrize("pid,col,value,page", GOLDEN)
def test_golden(catalog, pid, col, value, page):
    v = catalog[pid][col]
    assert v.value == value
    assert v.page == page


@needs_pdfs
def test_every_value_has_a_source(catalog):
    for pid, p in catalog.items():
        for col, v in p.items():
            assert v.source_file.endswith(".pdf")
            if v.origin != "derived":
                assert v.page is not None, (pid, col)


@needs_pdfs
def test_twenty_products(catalog):
    assert len(catalog) == 20
