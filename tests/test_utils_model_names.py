"""Invariant tests for (domain, version) -> model name reconstruction.

utils.py rebuilds canonical model names from the model_domain/model_version
columns of each bundled reference file. Those columns use four different
encodings across the data set:

    is_chronic    domain already prefixed ("CMS-HCC ESRD"), version "V21"
    hierarchies   domain bare ("ESRD"),  version "V20" / "R08" / "LC2"
    coefficients  domain bare ("ESRD"),  version "D21" / "C28" / "R08_PDP_ONLY"
    labels        domain bare ("ESRD"),  version "V20" / "R05"

A wrong key here does not raise - it produces an empty lookup and a quietly
incorrect RAF score, which is how RxHCC hierarchies and labels went unmatched
under "RxHCC Model R08". These tests pin the exact set of model names every
loader produces from every bundled file, so any change to the reconstruction
rule has to be deliberate.

Expected values pin the model keys produced by the loaders and include models
added to the bundled reference files. Entries such as "CMS-HCC Model V20"
come from reference rows for unsupported model versions.
"""

import pytest

from hccinfhir.utils import (
    _build_model_name,
    load_coefficients,
    load_hierarchies,
    load_is_chronic,
    load_labels,
)

CMS_CORE = [
    "CMS-HCC Model V22",
    "CMS-HCC Model V23",
    "CMS-HCC Model V24",
    "CMS-HCC Model V28",
]
LEAD = ["CMMI-HCC Concurrent Model V2", "CMMI-HCC Prospective Model V1"]
REACH = ["CMMI-HCC Concurrent Model V1"]

EXPECTED = {
    (load_is_chronic, "hcc_is_chronic.csv"): sorted(
        CMS_CORE + ["CMS-HCC ESRD Model V21", "CMS-HCC ESRD Model V24"]
    ),
    (load_is_chronic, "hcc_is_chronic_without_esrd_model.csv"): sorted(CMS_CORE),
    (load_hierarchies, "ra_hierarchies_2025.csv"): sorted(
        ["CMS-HCC Model V22", "CMS-HCC Model V24", "CMS-HCC Model V28"]
        + ["CMS-HCC ESRD Model V20", "CMS-HCC ESRD Model V24", "RxHCC Model V08"]
    ),
    (load_hierarchies, "ra_hierarchies_2026.csv"): sorted(
        CMS_CORE + LEAD + REACH
        + ["CMS-HCC Model V20", "CMS-HCC ESRD Model V21", "CMS-HCC ESRD Model V24"]
        + ["RxHCC Model V05", "RxHCC Model V08"]
    ),
    (load_coefficients, "ra_coefficients_2025.csv"): sorted(
        ["CMS-HCC Model V22", "CMS-HCC Model V24", "CMS-HCC Model V28"]
        + ["CMS-HCC ESRD Model V21", "CMS-HCC ESRD Model V24", "RxHCC Model V08"]
    ),
    (load_coefficients, "ra_coefficients_2026.csv"): sorted(
        CMS_CORE + LEAD + REACH
        + ["CMS-HCC Model V21", "CMS-HCC ESRD Model V21", "CMS-HCC ESRD Model V24"]
        + ["RxHCC Model V05", "RxHCC Model V08"]
    ),
    (load_coefficients, "ra_proposed_coefficients_2027.csv"): sorted(
        ["CMS-HCC Model V28"]
        + [
            "RxHCC Model V08 MAPD_ONLY",
            "RxHCC Model V08 PDP_AND_MAPD",
            "RxHCC Model V08 PDP_ONLY",
        ]
    ),
    (load_labels, "ra_labels_2026.csv"): sorted(
        CMS_CORE + REACH + ["CMS-HCC Model V20"]
        + ["CMS-HCC ESRD Model V21", "CMS-HCC ESRD Model V24"]
        + ["RxHCC Model V05", "RxHCC Model V08"]
    ),
}

# Row counts, so a reconstruction change cannot silently drop or merge keys.
EXPECTED_KEY_COUNTS = {
    (load_is_chronic, "hcc_is_chronic.csv"): 1280,
    (load_is_chronic, "hcc_is_chronic_without_esrd_model.csv"): 875,
    (load_hierarchies, "ra_hierarchies_2025.csv"): 235,
    (load_hierarchies, "ra_hierarchies_2026.csv"): 498,
    (load_coefficients, "ra_coefficients_2025.csv"): 5523,
    (load_coefficients, "ra_coefficients_2026.csv"): 8679,
    (load_coefficients, "ra_proposed_coefficients_2027.csv"): 3721,
    (load_labels, "ra_labels_2026.csv"): 868,
}


@pytest.mark.parametrize(
    ("loader", "filename"), list(EXPECTED), ids=lambda v: getattr(v, "__name__", v)
)
def test_loader_produces_expected_model_names(loader, filename):
    """Every bundled file resolves to exactly the model names it did before."""
    loaded = loader(filename)
    assert sorted({key[1] for key in loaded}) == EXPECTED[(loader, filename)]


@pytest.mark.parametrize(
    ("loader", "filename"),
    list(EXPECTED_KEY_COUNTS),
    ids=lambda v: getattr(v, "__name__", v),
)
def test_loader_key_counts_are_stable(loader, filename):
    """Key counts pin against keys being dropped or collapsed together."""
    assert len(loader(filename)) == EXPECTED_KEY_COUNTS[(loader, filename)]


def test_no_loader_emits_an_unnormalized_version_key():
    """No loader may leak a raw data-file version code into a model name.

    "RxHCC Model R08" is the specific regression: hierarchies and labels were
    keyed that way, so no RxHCC hierarchy was ever applied.
    """
    for loader, filename in EXPECTED:
        for _, model_name in loader(filename):
            version = model_name.rsplit(" ", 1)[-1].split("_")[0]
            assert not version.startswith(("R0", "C2", "D2", "LC", "LP", "RC")), (
                f"{loader.__name__}({filename}) produced {model_name!r}"
            )


@pytest.mark.parametrize(("domain", "version", "expected"), [
    # is_chronic encoding: domain already prefixed, V-prefixed version
    ("CMS-HCC", "V28", "CMS-HCC Model V28"),
    ("CMS-HCC ESRD", "V21", "CMS-HCC ESRD Model V21"),
    # hierarchies / labels encoding: bare domain
    ("ESRD", "V24", "CMS-HCC ESRD Model V24"),
    ("RxHCC", "R08", "RxHCC Model V08"),
    ("RxHCC", "R05", "RxHCC Model V05"),
    # coefficients encoding: letter-prefixed versions and plan variants
    ("CMS-HCC", "C28", "CMS-HCC Model V28"),
    ("ESRD", "D21", "CMS-HCC ESRD Model V21"),
    ("RxHCC", "R08_PDP_ONLY", "RxHCC Model V08 PDP_ONLY"),
    ("RxHCC", "R08_PDP_AND_MAPD", "RxHCC Model V08 PDP_AND_MAPD"),
    # CMMI-HCC file codes identify the program and scoring design
    ("CMMI-HCC", "RC1", "CMMI-HCC Concurrent Model V1"),
    ("CMMI-HCC", "LC1", "CMMI-HCC Concurrent Model V1"),
    ("CMMI-HCC", "LC2", "CMMI-HCC Concurrent Model V2"),
    ("CMMI-HCC", "LP1", "CMMI-HCC Prospective Model V1"),
])
def test_build_model_name_handles_every_encoding(domain, version, expected):
    """One rule covers all four encodings used across the bundled files."""
    assert _build_model_name(domain, version) == expected


@pytest.mark.parametrize(("domain", "version", "expected"), [
    ("CMS-HCC", "C28", "CMS-HCC Model V28"),
    ("ESRD", "D24", "CMS-HCC ESRD Model V24"),
    ("RxHCC", "R08_MAPD_ONLY", "RxHCC Model V08 MAPD_ONLY"),
])
def test_coefficient_style_versions_normalize_outside_coefficients(domain, version, expected):
    """A coefficient-style version code in any file now resolves correctly.

    Before unification only load_coefficients understood "C28"/"D24", and only
    for its own file; the same code in a hierarchy or label file would have
    produced an unreachable key, exactly as "R08" did.
    """
    assert _build_model_name(domain, version) == expected


def test_build_model_name_leaves_unrecognized_versions_alone():
    """An unknown version code is passed through rather than invented."""
    assert _build_model_name("CMS-HCC", "FUTURE") == "CMS-HCC Model FUTURE"
