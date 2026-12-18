import pytest

from hccinfhir import Demographics, HCCInFHIR, calculate_raf
from hccinfhir.constants import LEAD_CONCURRENT_MODEL, REACH_CONCURRENT_MODEL
from hccinfhir.defaults import coefficients_default, hierarchies_default, labels_default
from hccinfhir.model_interactions import create_hcc_counts


@pytest.fixture(scope="module")
def reach():
    return HCCInFHIR(model_name="reach-c-v1")


def test_rc1_reference_data_loads_under_the_canonical_name():
    assert sum(model == REACH_CONCURRENT_MODEL for _, model in coefficients_default) == 128
    assert sum(len(children) for (_, model), children in hierarchies_default.items()
               if model == REACH_CONCURRENT_MODEL) == 65
    assert sum(model == REACH_CONCURRENT_MODEL for _, model in labels_default) == 85


@pytest.mark.parametrize("model_name", ["reach-c-v1", "RC1", "LC1"])
def test_cms_table_6_beneficiary_c(model_name):
    diagnoses = ["E11.9", "N18.4", "N18.30"]
    result = calculate_raf(diagnoses, model_name=model_name, age=62, sex="F")
    processor = HCCInFHIR(model_name=model_name)

    assert result.model_name == REACH_CONCURRENT_MODEL
    assert set(result.hcc_list) == {"19", "137"}
    assert result.coefficients["HCC137_LT65"] == pytest.approx(0.4535)
    assert result.risk_score == pytest.approx(0.8036)
    assert processor.calculate_from_diagnosis(diagnoses, age=62, sex="F", orec="0", crec="0") == result


def test_lc2_selects_the_lead_concurrent_version():
    result = HCCInFHIR(model_name="LC2").calculate_from_diagnosis(["E11.9"], age=70, sex="M")

    assert result.model_name == LEAD_CONCURRENT_MODEL
    assert result.hcc_list == ["38"]
    assert result.risk_score == pytest.approx(0.0781)


def test_cms_table_6_beneficiary_d(reach):
    result = reach.calculate_from_diagnosis(
        ["C78.00", "M06.9", "G20.A1", "I21.9", "I73.9"], age=80, sex="M"
    )

    assert set(result.hcc_list) == {"8", "40", "78", "86", "108"}
    assert result.coefficients["D5"] == pytest.approx(0.0433)
    assert result.risk_score == pytest.approx(4.5642)
    assert next(hcc.label for hcc in result.hcc_details if hcc.hcc == "78") == (
        "Parkinson's and Huntington's Diseases"
    )


def test_reach_kidney_hierarchy_keeps_acute_and_chronic_hccs(reach):
    result = reach.calculate_from_diagnosis(["N17.9", "N18.4", "N18.30", "Z99.2"], age=64, sex="M")

    assert set(result.hcc_list) == {"135", "137"}
    assert result.coefficients["HCC137_LT65"] == pytest.approx(0.4535)
    assert result.risk_score == pytest.approx(1.5039)


def test_reach_counts_payment_hccs_after_hierarchy_including_zero_factors(reach):
    result = reach.calculate_from_diagnosis(
        ["E11.9", "E11.22", "I50.9", "J44.9", "I73.9", "N18.30", "Z99.2"], age=65, sex="M"
    )

    assert set(result.hcc_list) == {"18", "85", "108", "111", "138"}
    assert result.coefficients["138"] == 0
    assert result.coefficients["D5"] == pytest.approx(0.0433)


@pytest.mark.parametrize("count,expected", [(4, {}), (14, {"D14": 1}), (15, {"D15P": 1}), (17, {"D15P": 1})])
def test_reach_count_bands(count, expected):
    assert create_hcc_counts({str(i) for i in range(count)}, REACH_CONCURRENT_MODEL) == expected


@pytest.mark.parametrize(
    "age,months,indicator,increment",
    [
        (64, 3, None, 0),
        (64, 4, "LT65_PG49", 1.9729),
        (64, 10, "LT65_PG10P", 0.1835),
        (65, 9, "GE65_PG49", 2.3938),
        (65, 10, "GE65_PG10P", 0.2678),
    ],
)
def test_reach_graft_indicators_and_demographic_score(reach, age, months, indicator, increment):
    demographics = Demographics(age=age, sex="F", graft_months=months, new_enrollee=True)
    result = reach.run_from_service_data([], demographics)

    age_cell, base = ("F60_64", 0.1559) if age < 65 else ("F65_69", 0.1949)
    expected = {age_cell: base}
    if indicator is not None:
        expected[indicator] = increment
        assert result.interactions[indicator] == 1

    assert result.demographics.new_enrollee is True
    assert result.coefficients == pytest.approx(expected)
    assert result.risk_score_demographics == pytest.approx(base + increment)
    assert result.risk_score_hcc == 0
    assert result.risk_score_chronic_only == 0
