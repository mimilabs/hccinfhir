import pytest
from hccinfhir.model_hierarchies import apply_hierarchies
from hccinfhir.constants import get_hierarchy_model_name
from hccinfhir.defaults import hierarchies_default

def test_basic_hierarchy():
    """Test basic parent-child hierarchy removal"""
    # Example: Diabetes hierarchy where 17 > 18 > 19
    test_hierarchies = {
        ("17", "CMS-HCC Model V28"): {"18", "19"},
        ("18", "CMS-HCC Model V28"): {"19"}
    }

    # Test parent removes children
    cc_set = {"17", "18", "19"}
    result = apply_hierarchies(cc_set, "CMS-HCC Model V28", test_hierarchies)
    assert result == {"17"}

    # Test middle hierarchy
    cc_set = {"18", "19"}
    result = apply_hierarchies(cc_set, "CMS-HCC Model V28", test_hierarchies)
    assert result == {"18"}

def test_v28_special_rules():
    """Test V28-specific rules like CC 223 removal"""
    cc_set = {"223"}
    result = apply_hierarchies(cc_set, "CMS-HCC Model V28", {})
    assert "223" not in result

    # 223 should remain when other specified CCs exist
    cc_set = {"221", "223"}
    result = apply_hierarchies(cc_set, "CMS-HCC Model V28", {})
    assert "221" in result

def test_esrd_models():
    """Test ESRD model-specific rules"""
    # Test V21
    cc_set = {"134", "135"}
    result = apply_hierarchies(cc_set, "CMS-HCC ESRD Model V21", {})
    assert "134" not in result
    assert "135" in result

    # Test V24
    cc_set = {"134", "135", "136", "137"}
    result = apply_hierarchies(cc_set, "CMS-HCC ESRD Model V24", {})
    assert not {"134", "135", "136", "137"} & result

def test_multiple_hierarchies():
    """Test multiple hierarchies applied correctly"""
    test_hierarchies = {
        ("17", "CMS-HCC Model V28"): {"18", "19"},
        ("130", "CMS-HCC Model V28"): {"131", "132"}
    }

    cc_set = {"17", "18", "19", "130", "131", "132"}
    result = apply_hierarchies(cc_set, "CMS-HCC Model V28", test_hierarchies)
    assert result == {"17", "130"}

def test_input_immutability():
    """Test that input set is not modified"""
    test_hierarchies = {
        ("17", "CMS-HCC Model V28"): {"18", "19"}
    }

    cc_set = {"17", "18", "19"}
    original = cc_set.copy()
    _ = apply_hierarchies(cc_set, "CMS-HCC Model V28", test_hierarchies)
    assert cc_set == original

def test_empty_inputs():
    """Test edge cases with empty inputs"""
    assert apply_hierarchies(set(), "CMS-HCC Model V28", {}) == set()
    assert apply_hierarchies({"17"}, "CMS-HCC Model V28", {}) == {"17"}

def test_invalid_model():
    """Test behavior with invalid model version"""
    cc_set = {"17", "18"}
    result = apply_hierarchies(cc_set, "INVALID_MODEL", {})
    # Should still apply default hierarchies but no special rules
    assert "17" in result 

def test_hierarchy_model_name_resolution():
    """RxHCC variants share V08 hierarchies; every other model keeps its own.

    LEAD is the case that matters: it reuses V28 clinical data but ships its
    own LC2/LP1 hierarchy rows, so it must not resolve to V28 here.
    """
    assert get_hierarchy_model_name("RxHCC Model V08 PDP_ONLY") == "RxHCC Model V08"
    assert get_hierarchy_model_name("RxHCC Model V08 MAPD_ONLY") == "RxHCC Model V08"
    assert get_hierarchy_model_name("RxHCC Model V08") == "RxHCC Model V08"
    assert get_hierarchy_model_name("CMMI-HCC Concurrent Model V2") == "CMMI-HCC Concurrent Model V2"
    assert get_hierarchy_model_name("CMMI-HCC Prospective Model V1") == "CMMI-HCC Prospective Model V1"
    assert get_hierarchy_model_name("CMS-HCC Model V28") == "CMS-HCC Model V28"

def test_lead_uses_own_hierarchies_not_v28():
    """LEAD hierarchy lookups must come from the LEAD rows, not V28's."""
    test_hierarchies = {
        ("17", "CMS-HCC Model V28"): {"18", "19"},
        ("17", "CMMI-HCC Concurrent Model V2"): {"18"},
    }
    result = apply_hierarchies({"17", "18", "19"}, "CMMI-HCC Concurrent Model V2", test_hierarchies)
    assert result == {"17", "19"}

def test_rxhcc_variants_resolve_to_v08_hierarchies():
    """2027 plan variants have no hierarchy rows of their own."""
    for model_name in ("RxHCC Model V08 PDP_AND_MAPD", "RxHCC Model V08 PDP_ONLY",
                       "RxHCC Model V08 MAPD_ONLY"):
        result = apply_hierarchies({"30", "31"}, model_name, hierarchies_default)
        assert result == {"30"}, model_name
