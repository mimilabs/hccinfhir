from typing import Set, Dict, Tuple, Optional
from pathlib import Path
import importlib.resources
from hccinfhir.datamodels import ModelName, ProcFilteringFilename, DxCCMappingFilename
from hccinfhir.constants import LEAD_CONCURRENT_MODEL, LEAD_PROSPECTIVE_MODEL
from hccinfhir.model_edits import EditRule


def resolve_data_file(file_path: str) -> str:
    """
    Resolve data file location with clear search priority.

    Priority:
    1. Absolute path (if provided)
    2. Relative to current working directory
    3. Package data directory

    Args:
        file_path: Filename or path to the file (e.g., "ra_dx_to_cc_2026.csv"
                   or "/custom/path/file.csv")

    Returns:
        Full path to the resolved file

    Raises:
        FileNotFoundError: If file cannot be found in any location
    """
    path = Path(file_path)

    # 1. If absolute path provided, use it directly
    if path.is_absolute():
        if path.exists():
            return str(path)
        raise FileNotFoundError(f"File not found: {path}")

    # 2. Check current working directory
    cwd_path = Path.cwd() / file_path
    if cwd_path.exists():
        return str(cwd_path)

    # 3. Check package data directory
    try:
        with importlib.resources.path('hccinfhir.data', file_path) as pkg_path:
            if pkg_path.exists():
                return str(pkg_path)
    except (FileNotFoundError, TypeError):
        pass

    raise FileNotFoundError(
        f"File '{file_path}' not found in:\n"
        f"  - Current directory: {Path.cwd()}\n"
        f"  - Package data: hccinfhir.data"
    )


def _build_model_name(model_domain: str, model_version: str) -> ModelName:
    """Rebuild a canonical model name from a reference file's domain/version.

    The bundled data files do not agree on how they encode either column:

        is_chronic    domain already prefixed ("CMS-HCC ESRD"), version "V21"
        hierarchies   domain bare ("ESRD"),  version "V20" / "R08" / "LC2"
        coefficients  domain bare ("ESRD"),  version "D21" / "R08_PDP_ONLY"
        labels        domain bare ("ESRD"),  version "V20" / "R05"

    Every loader therefore needs the same three steps, and used to spell them
    four slightly different ways. Divergence here fails silently - a wrong key
    yields an empty lookup and a quietly incorrect RAF score rather than an
    error - which is how RxHCC hierarchies and labels ended up under the
    unreachable key "RxHCC Model R08".

    Args:
        model_domain: model_domain column, e.g. "CMS-HCC", "ESRD", "RxHCC"
        model_version: model_version column, e.g. "V28", "C28", "R08_PDP_ONLY"

    Returns:
        Canonical model name, e.g. "CMS-HCC ESRD Model V21",
        "RxHCC Model V08 PDP_ONLY".
    """
    # LEAD carries explicit names rather than a version number.
    if model_domain == 'CMMI-HCC':
        if model_version == 'LC2':
            return LEAD_CONCURRENT_MODEL
        if model_version == 'LP1':
            return LEAD_PROSPECTIVE_MODEL

    # Split an optional plan variant: "R08_PDP_ONLY" -> "R08" + "PDP_ONLY"
    base_version, _, variant = model_version.partition('_')

    # ESRD rows name the domain bare; is_chronic already prefixes it.
    if model_domain == 'ESRD':
        model_domain = 'CMS-HCC ESRD'

    # Version codes vary by file only in their leading letter: V28/C28 -> V28,
    # D21 -> V21, R08 -> V08. Trailing digits are the version number.
    version_num = base_version[-2:]
    version = f"V{version_num}" if version_num.isdigit() else base_version

    model_name = f"{model_domain} Model {version}"
    if variant:
        model_name = f"{model_name} {variant}"
    return model_name


def load_is_chronic(file_path: str) -> Dict[Tuple[str, ModelName], bool]:
    """
    Load a CSV file into a dictionary mapping (cc, model_name) to a boolean value indicating whether the HCC is chronic.

    Args:
        file_path: Filename or path to the CSV file

    Returns:
        Dictionary mapping (cc, model_name) to boolean chronic indicator

    Raises:
        FileNotFoundError: If file cannot be found
        RuntimeError: If file cannot be loaded or parsed
    """
    mapping: Dict[Tuple[str, ModelName], bool] = {}

    try:
        resolved_path = resolve_data_file(file_path)
        with open(resolved_path, "r", encoding="utf-8") as file:
            content = file.read()
    except FileNotFoundError as e:
        raise FileNotFoundError(f"Could not load is_chronic mapping: {e}")
    except Exception as e:
        raise RuntimeError(f"Error loading mapping file '{file_path}': {e}")

    for line in content.splitlines()[1:]:  # Skip header
        try:
            hcc, is_chronic, model_version, model_domain = line.strip().split(',')
            cc = hcc.replace('HCC', '')
            model_name = _build_model_name(model_domain, model_version)
            key = (cc, model_name)
            if key not in mapping:
                mapping[key] = (is_chronic == 'Y')
        except ValueError:
            continue  # Skip malformed lines

    return mapping 

def load_proc_filtering(file_path: ProcFilteringFilename) -> Set[str]:
    """
    Load a single-column CSV file into a set of strings.

    Args:
        file_path: Filename or path to the CSV file

    Returns:
        Set of strings from the CSV file

    Raises:
        FileNotFoundError: If file cannot be found
        RuntimeError: If file cannot be loaded
    """
    try:
        resolved_path = resolve_data_file(file_path)
        with open(resolved_path, "r", encoding="utf-8") as file:
            content = file.read()
    except FileNotFoundError as e:
        raise FileNotFoundError(f"Could not load proc_filtering file: {e}")
    except Exception as e:
        raise RuntimeError(f"Error loading file '{file_path}': {e}")

    return set(content.splitlines())

def load_dx_to_cc_mapping(file_path: DxCCMappingFilename) -> Dict[Tuple[str, ModelName], Set[str]]:
    """
    Load diagnosis to CC mapping from a CSV file.
    Expected format: diagnosis_code,cc,model_name

    Args:
        file_path: Filename or path to the CSV file

    Returns:
        Dictionary mapping (diagnosis_code, model_name) to a set of CC codes

    Raises:
        FileNotFoundError: If file cannot be found
        RuntimeError: If file cannot be loaded or parsed
    """
    mapping: Dict[Tuple[str, ModelName], Set[str]] = {}

    try:
        resolved_path = resolve_data_file(file_path)
        with open(resolved_path, "r", encoding="utf-8") as file:
            content = file.read()
    except FileNotFoundError as e:
        raise FileNotFoundError(f"Could not load dx_to_cc mapping: {e}")
    except Exception as e:
        raise RuntimeError(f"Error loading mapping file '{file_path}': {e}")

    for line in content.splitlines()[1:]:  # Skip header
        try:
            diagnosis_code, cc, model_name = line.strip().split(',')
            key = (diagnosis_code, model_name)
            if key not in mapping:
                mapping[key] = {cc}
            else:
                mapping[key].add(cc)
        except ValueError:
            continue  # Skip malformed lines

    return mapping


def load_hierarchies(file_path: str) -> Dict[Tuple[str, ModelName], Set[str]]:
    """
    Load hierarchies from a CSV file.
    Expected format: cc_parent,cc_child,model_domain,model_version,...

    Args:
        file_path: Filename or path to the CSV file

    Returns:
        Dictionary mapping (cc_parent, model_name) to a set of child CCs

    Raises:
        FileNotFoundError: If file cannot be found
        RuntimeError: If file cannot be loaded or parsed
    """
    hierarchies: Dict[Tuple[str, ModelName], Set[str]] = {}

    try:
        resolved_path = resolve_data_file(file_path)
        with open(resolved_path, "r", encoding="utf-8") as file:
            content = file.read()
    except FileNotFoundError as e:
        raise FileNotFoundError(f"Could not load hierarchies: {e}")
    except Exception as e:
        raise RuntimeError(f"Error loading hierarchies file '{file_path}': {e}")

    for line in content.splitlines()[1:]:  # Skip header
        try:
            parts = line.strip().split(',')
            cc_parent, cc_child, model_domain, model_version = parts[0], parts[1], parts[2], parts[3]

            model_name = _build_model_name(model_domain, model_version)

            key = (cc_parent, model_name)
            if key not in hierarchies:
                hierarchies[key] = {cc_child}
            else:
                hierarchies[key].add(cc_child)
        except (ValueError, IndexError):
            continue  # Skip malformed lines

    return hierarchies


def load_coefficients(file_path: str) -> Dict[Tuple[str, ModelName], float]:
    """
    Load coefficients from a CSV file.
    Expected format: coefficient,value,model_domain,model_version

    Args:
        file_path: Filename or path to the CSV file

    Returns:
        Dictionary mapping (coefficient_name, model_name) to float value

    Raises:
        FileNotFoundError: If file cannot be found
        RuntimeError: If file cannot be loaded or parsed
    """
    coefficients: Dict[Tuple[str, ModelName], float] = {}

    try:
        resolved_path = resolve_data_file(file_path)
        with open(resolved_path, "r", encoding="utf-8") as file:
            content = file.read()
    except FileNotFoundError as e:
        raise FileNotFoundError(f"Could not load coefficients: {e}")
    except Exception as e:
        raise RuntimeError(f"Error loading coefficients file '{file_path}': {e}")

    for line in content.splitlines()[1:]:  # Skip header
        try:
            parts = line.strip().split(',')
            coefficient, value, model_domain, model_version = parts[0], parts[1], parts[2], parts[3]

            model_name = _build_model_name(model_domain, model_version)

            key = (coefficient.lower(), model_name)
            coefficients[key] = float(value)
        except (ValueError, IndexError):
            continue  # Skip malformed lines

    return coefficients


def load_race_ethnicity(file_path: str = "ph_race_and_ethnicity_cdc_v1.3.csv") -> Dict[str, str]:
    """
    Load CDC race and ethnicity codes from CSV file.
    Expected format: Concept Code,Hierarchical Property,Concept Name,...

    Args:
        file_path: Filename or path to the CSV file

    Returns:
        Dictionary mapping concept code to concept name

    Raises:
        FileNotFoundError: If file cannot be found
        RuntimeError: If file cannot be loaded or parsed
    """
    mapping: Dict[str, str] = {}

    try:
        resolved_path = resolve_data_file(file_path)
        with open(resolved_path, "r", encoding="utf-8", errors="replace") as file:
            content = file.read()
    except FileNotFoundError as e:
        raise FileNotFoundError(f"Could not load race/ethnicity mapping: {e}")
    except Exception as e:
        raise RuntimeError(f"Error loading race/ethnicity file '{file_path}': {e}")

    for line in content.splitlines()[1:]:  # Skip header
        try:
            parts = line.split(',')
            if len(parts) >= 3:
                concept_code = parts[0].strip()
                concept_name = parts[2].strip()
                if concept_code and concept_name:
                    mapping[concept_code] = concept_name
        except (ValueError, IndexError):
            continue  # Skip malformed lines

    return mapping


def load_labels(file_path: str) -> Dict[Tuple[str, ModelName], str]:
    """
    Load HCC labels from a CSV file.
    Expected format: cc,label,model_domain,model_version,...

    Args:
        file_path: Filename or path to the CSV file

    Returns:
        Dictionary mapping (cc, model_name) to label string

    Raises:
        FileNotFoundError: If file cannot be found
        RuntimeError: If file cannot be loaded or parsed
    """
    labels: Dict[Tuple[str, ModelName], str] = {}

    try:
        resolved_path = resolve_data_file(file_path)
        with open(resolved_path, "r", encoding="utf-8") as file:
            content = file.read()
    except FileNotFoundError as e:
        raise FileNotFoundError(f"Could not load labels: {e}")
    except Exception as e:
        raise RuntimeError(f"Error loading labels file '{file_path}': {e}")

    for line in content.splitlines()[1:]:  # Skip header
        try:
            parts = line.strip().split(',')
            if len(parts) < 4:
                continue
            cc_raw, label, model_domain, model_version = parts[0], parts[1], parts[2], parts[3]

            # Strip RXHCC/HCC prefix if present to get just the number
            if cc_raw.upper().startswith('RXHCC'):
                cc = cc_raw[5:]
            elif cc_raw.upper().startswith('HCC'):
                cc = cc_raw[3:]
            else:
                cc = cc_raw

            # Handle quoted labels with commas
            if label.startswith('"'):
                # Find closing quote
                label_parts = [label]
                for i, p in enumerate(parts[2:], start=2):
                    if p.endswith('"'):
                        label_parts.append(p)
                        # Recalculate domain and version after the quoted label
                        model_domain = parts[i + 1] if len(parts) > i + 1 else ''
                        model_version = parts[i + 2] if len(parts) > i + 2 else ''
                        break
                    label_parts.append(p)
                label = ','.join(label_parts).strip('"')

            model_name = _build_model_name(model_domain, model_version)

            key = (cc, model_name)
            if key not in labels:
                labels[key] = label
        except (ValueError, IndexError):
            continue  # Skip malformed lines

    return labels


def load_edits(file_path: str = "ra_dx_edits.csv") -> Dict[Tuple[str, ModelName], EditRule]:
    """
    Load age/sex edit rules from a CSV file.
    Expected format: icd10,edit_type,sex,age_min,age_max,action,cc_override,model,description

    These edits implement the hardcoded rules from CMS SAS macros (e.g., V28I0ED3)
    that modify CC assignments based on patient age or sex.

    Args:
        file_path: Filename or path to the CSV file

    Returns:
        Dictionary mapping (icd10, model_name) to EditRule

    Raises:
        FileNotFoundError: If file cannot be found
        RuntimeError: If file cannot be loaded or parsed
    """
    edits: Dict[Tuple[str, ModelName], EditRule] = {}

    try:
        resolved_path = resolve_data_file(file_path)
        with open(resolved_path, "r", encoding="utf-8") as file:
            content = file.read()
    except FileNotFoundError as e:
        raise FileNotFoundError(f"Could not load edits: {e}")
    except Exception as e:
        raise RuntimeError(f"Error loading edits file '{file_path}': {e}")

    for line in content.splitlines()[1:]:  # Skip header
        try:
            parts = line.strip().split(',')
            if len(parts) < 8:
                continue

            icd10 = parts[0].strip()
            edit_type = parts[1].strip()
            sex = parts[2].strip() if parts[2].strip() else None
            age_min = int(parts[3]) if parts[3].strip() else None
            age_max = int(parts[4]) if parts[4].strip() else None
            action = parts[5].strip()
            cc_override = parts[6].strip() if parts[6].strip() else None
            model_name = parts[7].strip()

            rule = EditRule(
                edit_type=edit_type,
                sex=sex,
                age_min=age_min,
                age_max=age_max,
                action=action,
                cc_override=cc_override
            )

            key = (icd10, model_name)
            edits[key] = rule

        except (ValueError, IndexError):
            continue  # Skip malformed lines

    return edits
