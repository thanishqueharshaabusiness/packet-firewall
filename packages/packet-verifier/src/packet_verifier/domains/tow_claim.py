"""Fields for the tow_claim domain. A new domain is a new file like this one."""

from packet_verifier.schemas import DocumentType, DomainSpec, FieldSpec, FieldType

T, M, D, C, ID = (
    FieldType.TEXT,
    FieldType.MONEY,
    FieldType.DATE,
    FieldType.CHECKBOX,
    FieldType.ID_NUMBER,
)


def _f(name, ftype, sensitive=False, required=True, repeated=False):
    return FieldSpec(
        field_name=name,
        field_type=ftype,
        is_sensitive=sensitive,
        required=required,
        repeated=repeated,
    )


TOW_CLAIM = DomainSpec(
    domain="tow_claim",
    fields_by_doc_type={
        DocumentType.TOW_SLIP.value: (
            _f("slip_number", ID),
            _f("tow_date", D),
            _f("tow_company", T),
            _f("owner_name", T, sensitive=True),
            _f("vehicle_plate", ID, sensitive=True),
            _f("vin", ID, sensitive=True),
            _f("pickup_location", T, sensitive=True),
            _f("dropoff_location", T),
            _f("hookup_fee", M),
            _f("mileage_fee", M),
            _f("total_charge", M),
            _f("operator_signature", C),
        ),
        DocumentType.REPAIR_INVOICE.value: (
            _f("invoice_number", ID),
            _f("invoice_date", D),
            _f("shop_name", T),
            _f("customer_name", T, sensitive=True),
            _f("vin", ID, sensitive=True),
            _f("claim_number", ID, sensitive=True),
            _f("line_description", T, repeated=True),
            _f("line_quantity", T, repeated=True),
            _f("line_unit_price", M, repeated=True),
            _f("line_amount", M, repeated=True),
            _f("subtotal", M),
            _f("tax", M),
            _f("total_due", M),
        ),
        DocumentType.INSURANCE_CLAIM_FORM.value: (
            _f("claim_number", ID, sensitive=True),
            _f("policy_number", ID, sensitive=True),
            _f("insured_name", T, sensitive=True),
            _f("insured_phone", ID, sensitive=True, required=False),
            _f("date_of_loss", D),
            _f("loss_location", T, sensitive=True),
            _f("vin", ID, sensitive=True),
            _f("police_report_filed", C),
            _f("vehicle_drivable", C),
            _f("other_vehicle_involved", C),
            _f("injuries_reported", C),
            _f("insured_signature", C),
            _f("date_signed", D),
        ),
        DocumentType.DRIVER_ID.value: (
            _f("license_number", ID, sensitive=True),
            _f("full_name", T, sensitive=True),
            _f("date_of_birth", D, sensitive=True),
            _f("address", T, sensitive=True),
            _f("issue_date", D),
            _f("expiration_date", D),
        ),
        DocumentType.DAMAGE_PHOTO.value: (),
    },
)
