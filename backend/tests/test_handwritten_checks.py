"""Handwritten/scanned documents: the age must fit the date of birth, and values read from an image are flagged."""
from app.engine.aggregate import unclear_flags
from app.extract.pipeline import age_conflict, merge
from app.schemas import DocExtraction, DocType, ExtractedField, FlagKind

DATES = {"patient_dob": "1995-03-12", "admission_date": "2026-11-20", "discharge_date": "2026-11-23"}


def doc(dtype, text="", **fields):
    return DocExtraction(doc_type=dtype, source_file=f"{dtype.value}.jpg", text=text,
                         fields={k: ExtractedField(name=k, value=v, confidence=0.75, source_doc=dtype.value)
                                 for k, v in fields.items()})


def test_age_that_fits_the_birth_date_is_fine():
    assert age_conflict({"bill": doc(DocType.BILL, patient_age=31)}, DATES) is None


def test_misread_age_is_caught():
    c = age_conflict({"bill": doc(DocType.BILL, patient_age=37)}, DATES)
    assert c and c.field == "patient_age" and c.values == {"bill": 37, "age from date of birth": 31}


def test_age_at_discharge_is_also_accepted():
    dates = {**DATES, "patient_dob": "1995-11-22"}          # turned 31 on the second day of the stay
    assert age_conflict({"bill": doc(DocType.BILL, patient_age=30)}, dates) is None
    assert age_conflict({"bill": doc(DocType.BILL, patient_age=31)}, dates) is None
    assert age_conflict({"bill": doc(DocType.BILL, patient_age=29)}, dates) is not None


def test_nothing_to_compare_means_no_conflict():
    assert age_conflict({"bill": doc(DocType.BILL, patient_age=37)}, {"patient_dob": None}) is None
    assert age_conflict({"bill": doc(DocType.BILL)}, DATES) is None


def test_merge_reports_the_age_conflict_and_lowers_its_confidence():
    pe = merge({"bill": doc(DocType.BILL, patient_age=37),
                "discharge_summary": doc(DocType.DISCHARGE_SUMMARY, patient_dob="1995-03-12", admission_date="2026-11-20")})
    assert [c.field for c in pe.conflicts] == ["patient_age"]
    assert next(f for f in pe.claim.fields if f.name == "patient_age").confidence < 0.75


def test_values_from_an_image_are_flagged_as_unclear():
    pe = merge({"bill": doc(DocType.BILL, patient_age=31, bill_total=99200),
                "discharge_summary": doc(DocType.DISCHARGE_SUMMARY, patient_dob="1995-03-12", admission_date="2026-11-20")})
    (flag,) = unclear_flags(pe)
    assert flag.kind == FlagKind.UNCLEAR and "bill total: 99200" in flag.evidence


def test_text_documents_are_not_flagged():
    pe = merge({"bill": doc(DocType.BILL, text="Final hospital bill ...", bill_total=99200)})
    assert unclear_flags(pe) == []
