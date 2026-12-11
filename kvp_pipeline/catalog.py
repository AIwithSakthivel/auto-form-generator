"""
Document catalog: which document types we recognise, which keys each can yield, and how keys
from different documents evidence the same vendor-neutral FACT.

Layering
  document KVP (format X, exactly as printed)  ->  fact (canonical, reconciled across documents)
  -> form field (template format Y, via the form definition's `kvp_mapping`)

Field types drive normalisation in normalize.py.
"""
CATALOG_VERSION = "1.2.0"   # 1.1: idv, FC number, tax receipt, ontology-required facts; 1.2: weights, badge no, permit type (New India)

# key: (field_type, description shown to the model)
DOC_TYPES: dict[str, dict] = {
    "vehicle_rc": {
        "title": "Vehicle Registration Certificate (RC smart card or RC book), front or back",
        "fields": {
            "regn_number": ("regn_number", "Registration number / Regn. Number"),
            "date_of_regn": ("date", "Date of registration"),
            "regn_validity": ("text", "Registration validity (may be a date or text such as 'As per Fitness')"),
            "chassis_number": ("chassis", "Chassis number / VIN, exactly as printed including any '~' suffix"),
            "engine_number": ("engine", "Engine / Motor number"),
            "owner_name": ("name", "Owner name"),
            "owner_relation_name": ("name", "Son/Wife/Daughter of"),
            "owner_serial": ("integer", "Owner serial number"),
            "address": ("address", "Owner address, all lines"),
            "fuel": ("text", "Fuel type"),
            "emission_norms": ("text", "Emission norms"),
            "card_issue_date": ("date", "Card issue date (often printed vertically)"),
            "vehicle_class": ("text", "Vehicle class, e.g. Motor Cab, Motor Car, LMV"),
            "maker_name": ("text", "Maker's name"),
            "model_name": ("text", "Model name"),
            "colour": ("text", "Colour"),
            "body_type": ("text", "Body type"),
            "seating_capacity": ("integer", "Seating capacity (in all)"),
            "mfg_month_year": ("month_year", "Month-Year of manufacture"),
            "cubic_capacity": ("integer", "Cubic capacity (cc)"),
            "unladen_weight": ("integer", "Unladen weight in kg (from the Unladen / Laden / Gross weight row)"),
            "laden_weight": ("integer", "Laden / gross vehicle weight in kg (from the Unladen / Laden / Gross weight row)"),
            "financier_name": ("text", "Financier / hypothecation name; status 'blank' if the label is printed with no value"),
            "registration_authority": ("text", "Registration authority / RTO"),
        },
    },
    "insurance_policy_schedule": {
        "title": "Motor insurance certificate / policy schedule",
        "fields": {
            "insurer_name": ("text", "Insurance company name"),
            "product_name": ("text", "Policy product / package name"),
            "policy_number": ("text", "Policy No (with slashes exactly as printed)"),
            "insured_name": ("name", "Insured's name exactly as printed (incl. title such as MR)"),
            "insured_address": ("address", "Insured's address, all lines"),
            "pan": ("pan", "PAN of the insured"),
            "mobile": ("mobile", "Validated mobile number of the insured (only the number)"),
            "email": ("email", "Email of the insured"),
            "period_from": ("date", "Start of the period of insurance, as printed (date and time text)"),
            "period_to": ("date", "End of the period of insurance, as printed (date and time text)"),
            "issue_office": ("text", "Issuing office name"),
            "issue_office_code": ("text", "Issuing office code"),
            "registration_number": ("regn_number", "Vehicle registration number"),
            "engine_number": ("engine", "Engine / motor number"),
            "chassis_number": ("chassis", "Chassis number / VIN as printed (join wrapped lines)"),
            "make_model": ("text", "Make - model"),
            "body_type": ("text", "Type of body"),
            "fuel": ("text", "Type of fuel"),
            "year_of_manufacture": ("year", "Year of manufacture"),
            "seating_capacity": ("text", "Seating capacity as printed (e.g. '4 + 1')"),
            "cubic_capacity": ("integer", "Cubic capacity"),
            "total_premium": ("amount", "Total premium"),
            "idv": ("amount", "IDV - Insured Declared Value of the vehicle"),
        },
    },
    "driving_licence": {
        "title": "Driving licence (card), front or back",
        "fields": {
            "dl_number": ("dl_number", "Driving licence number"),
            "holder_name": ("name", "Licence holder name"),
            "relation_name": ("name", "Son/Daughter/Wife of"),
            "date_of_birth": ("date", "Date of birth"),
            "date_of_issue": ("date", "Date of issue"),
            "valid_till_non_transport": ("date", "Validity for non-transport vehicles (marked NT or N)"),
            "valid_till_transport": ("date", "Validity for transport vehicles (marked T)"),
            "blood_group": ("text", "Blood group"),
            "address": ("address", "Holder address, all lines"),
            "vehicle_classes": ("text", "Authorised vehicle classes with their dates, e.g. 'LMV 05-02-2015; MCWG 05-02-2015'"),
            "badge_date": ("date", "Badge date (transport badge)"),
            "badge_number": ("text", "Badge number (transport badge), only if a badge number is printed"),
            "issuing_authority": ("text", "Issuing authority / RTO"),
        },
    },
    "pan_card": {
        "title": "PAN card (Income Tax Department)",
        "fields": {
            "pan_number": ("pan", "Permanent Account Number"),
            "name": ("name", "Card holder name"),
            "father_name": ("name", "Father's name"),
            "date_of_birth": ("date", "Date of birth"),
        },
    },
    "aadhaar_card": {
        "title": "Aadhaar card (UIDAI), front or back. NEVER output the Aadhaar number or VID.",
        "fields": {
            "name": ("name", "Name in English"),
            "date_of_birth": ("date", "Date of birth"),
            "gender": ("gender", "Gender in English"),
            "address": ("address", "Address in English (ignore the regional-language block)"),
            "relation_name": ("name", "Name after S/O, D/O, W/O or C/O in the English address"),
            "aadhaar_last4": ("last4", "ONLY the last 4 digits of the Aadhaar number"),
        },
    },
    "fitness_certificate": {
        "title": "Certificate of fitness (Form 38, transport vehicles)",
        "fields": {
            "certificate_number": ("text", "Fitness certificate (FC) number, only if a field labelled as the certificate number is printed"),
            "registration_number": ("regn_number", "Registration No"),
            "chassis_number": ("chassis", "Chassis No"),
            "engine_number": ("engine", "Engine No"),
            "seating_capacity": ("text", "Seating capacity as printed"),
            "body_type": ("text", "Type of body"),
            "manufacturing_year": ("year", "Manufacturing year"),
            "vehicle_category": ("text", "Category of vehicle"),
            "inspected_on": ("date", "Inspected on"),
            "valid_till": ("date", "Certificate will expire on"),
            "next_inspection_due": ("date", "Next inspection due date"),
        },
    },
    "vehicle_permit": {
        "title": "Transport permit (e.g. contract carriage / motor cab permit)",
        "fields": {
            "permit_number": ("text", "Permit No"),
            "permit_type": ("text", "Type / category of permit, e.g. Contract Carriage, Goods Carriage, Tourist"),
            "holder_name": ("name", "Name of the permit holder"),
            "relation_name": ("name", "Father's/Husband's name"),
            "address": ("address", "Permanent address"),
            "registration_number": ("regn_number", "Registration mark of the vehicle"),
            "make_model": ("text", "Make/Model"),
            "date_of_regn": ("date", "Date of registration"),
            "chassis_number": ("chassis", "Chassis number"),
            "engine_number": ("engine", "Engine number"),
            "vehicle_class": ("text", "Class of vehicle"),
            "seating_capacity": ("integer", "No of passengers incl. driver"),
            "fuel": ("text", "Fuel type"),
            "valid_from": ("date", "Validity of the permit - from"),
            "valid_to": ("date", "Validity of the permit - to"),
            "region": ("text", "Route / region covered"),
        },
    },
    "tax_receipt": {
        "title": "Motor vehicle tax receipt / road tax token",
        "fields": {
            "receipt_number": ("text", "Tax receipt / token number"),
            "registration_number": ("regn_number", "Vehicle registration number"),
            "valid_from": ("date", "Tax paid from / validity start"),
            "valid_to": ("date", "Tax valid up to"),
            "amount": ("amount", "Tax amount paid"),
        },
    },
    "other": {"title": "Any other document or a blank / unreadable page", "fields": {}},
}

# fact -> ordered sources (first = most authoritative), comparator type
FACTS: dict[str, dict] = {
    "person.name": {"type": "name", "sources": [
        ("insurance_policy_schedule", "insured_name"), ("vehicle_rc", "owner_name"), ("driving_licence", "holder_name"),
        ("aadhaar_card", "name"), ("vehicle_permit", "holder_name"), ("pan_card", "name")]},
    "person.relation_name": {"type": "name", "sources": [
        ("vehicle_rc", "owner_relation_name"), ("driving_licence", "relation_name"), ("vehicle_permit", "relation_name"),
        ("aadhaar_card", "relation_name"), ("pan_card", "father_name")]},
    "person.date_of_birth": {"type": "date", "sources": [
        ("driving_licence", "date_of_birth"), ("aadhaar_card", "date_of_birth"), ("pan_card", "date_of_birth")]},
    "person.gender": {"type": "gender", "sources": [("aadhaar_card", "gender")]},
    "person.address": {"type": "address", "sources": [
        ("insurance_policy_schedule", "insured_address"), ("vehicle_rc", "address"), ("driving_licence", "address"),
        ("aadhaar_card", "address"), ("vehicle_permit", "address")]},
    "person.mobile": {"type": "mobile", "sources": [("insurance_policy_schedule", "mobile")]},
    "person.email": {"type": "email", "sources": [("insurance_policy_schedule", "email")]},
    "person.pan": {"type": "pan", "sources": [("pan_card", "pan_number"), ("insurance_policy_schedule", "pan")]},
    "policy.insurer": {"type": "text", "sources": [("insurance_policy_schedule", "insurer_name")]},
    "policy.number": {"type": "text", "sources": [("insurance_policy_schedule", "policy_number")]},
    "policy.period_from": {"type": "date", "sources": [("insurance_policy_schedule", "period_from")]},
    "policy.period_to": {"type": "date", "sources": [("insurance_policy_schedule", "period_to")]},
    "vehicle.registration_number": {"type": "regn_number", "sources": [
        ("vehicle_rc", "regn_number"), ("insurance_policy_schedule", "registration_number"),
        ("fitness_certificate", "registration_number"), ("vehicle_permit", "registration_number")]},
    "vehicle.chassis_number": {"type": "chassis", "sources": [
        ("vehicle_rc", "chassis_number"), ("fitness_certificate", "chassis_number"),
        ("vehicle_permit", "chassis_number"), ("insurance_policy_schedule", "chassis_number")]},
    "vehicle.engine_number": {"type": "engine", "sources": [
        ("vehicle_rc", "engine_number"), ("insurance_policy_schedule", "engine_number"),
        ("fitness_certificate", "engine_number"), ("vehicle_permit", "engine_number")]},
    "vehicle.class": {"type": "text", "sources": [("vehicle_rc", "vehicle_class"), ("vehicle_permit", "vehicle_class")]},
    "vehicle.make": {"type": "text", "sources": [("vehicle_rc", "maker_name")]},
    "vehicle.model": {"type": "text", "sources": [("vehicle_rc", "model_name"), ("insurance_policy_schedule", "make_model")]},
    "vehicle.fuel": {"type": "text", "sources": [("vehicle_rc", "fuel"), ("insurance_policy_schedule", "fuel"), ("vehicle_permit", "fuel")]},
    "vehicle.date_of_registration": {"type": "date", "sources": [("vehicle_rc", "date_of_regn"), ("vehicle_permit", "date_of_regn")]},
    "vehicle.financier_name": {"type": "text", "sources": [("vehicle_rc", "financier_name")]},
    "licence.number": {"type": "dl_number", "sources": [("driving_licence", "dl_number")]},
    "licence.holder_name": {"type": "name", "sources": [("driving_licence", "holder_name")]},
    "licence.valid_till_transport": {"type": "date", "sources": [("driving_licence", "valid_till_transport")]},
    "licence.valid_till_non_transport": {"type": "date", "sources": [("driving_licence", "valid_till_non_transport")]},
    "fitness.valid_till": {"type": "date", "sources": [("fitness_certificate", "valid_till")]},
    "fitness.certificate_number": {"type": "text", "sources": [("fitness_certificate", "certificate_number")]},
    "permit.number": {"type": "text", "sources": [("vehicle_permit", "permit_number")]},
    "permit.valid_from": {"type": "date", "sources": [("vehicle_permit", "valid_from")]},
    "permit.valid_to": {"type": "date", "sources": [("vehicle_permit", "valid_to")]},
    "tax.receipt_number": {"type": "text", "sources": [("tax_receipt", "receipt_number")]},
    "tax.valid_from": {"type": "date", "sources": [("tax_receipt", "valid_from")]},
    "tax.valid_to": {"type": "date", "sources": [("tax_receipt", "valid_to")]},
    "policy.idv": {"type": "amount", "sources": [("insurance_policy_schedule", "idv")]},
    "vehicle.mfg_year": {"type": "month_year", "sources": [("vehicle_rc", "mfg_month_year")]},
    "licence.date_of_birth": {"type": "date", "sources": [("driving_licence", "date_of_birth")]},
    "person.aadhaar_last4": {"type": "last4", "sources": [("aadhaar_card", "aadhaar_last4")]},
    # 1.2 (New India claim form)
    "vehicle.cubic_capacity": {"type": "integer", "sources": [("vehicle_rc", "cubic_capacity"), ("insurance_policy_schedule", "cubic_capacity")]},
    "vehicle.seating_capacity": {"type": "integer", "sources": [("vehicle_rc", "seating_capacity"), ("vehicle_permit", "seating_capacity")]},
    "vehicle.unladen_weight": {"type": "integer", "sources": [("vehicle_rc", "unladen_weight")]},
    "vehicle.laden_weight": {"type": "integer", "sources": [("vehicle_rc", "laden_weight")]},
    "licence.badge_number": {"type": "text", "sources": [("driving_licence", "badge_number")]},
    "licence.vehicle_classes": {"type": "text", "sources": [("driving_licence", "vehicle_classes")]},
    "licence.issuing_authority": {"type": "text", "sources": [("driving_licence", "issuing_authority")]},
    "permit.type": {"type": "text", "sources": [("vehicle_permit", "permit_type")]},
}


def all_keys() -> list[str]:
    keys = set()
    for spec in DOC_TYPES.values():
        keys.update(spec["fields"].keys())
    return sorted(keys)


def field_type(doc_type: str, key: str) -> str | None:
    spec = DOC_TYPES.get(doc_type, {}).get("fields", {}).get(key)
    return spec[0] if spec else None
