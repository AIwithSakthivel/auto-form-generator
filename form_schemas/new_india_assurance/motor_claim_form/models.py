"""
New India Assurance - Motor claim packet, D.O. Tiruvannamalai (5 pages)
form_id: new_india_assurance.motor_claim_form  |  v1

  p1 Claim intimation letter          p2-3 Motor own damage claim form
  p4 Repairers' settlement intimation voucher (D.O. 713000)    p5 Satisfaction voucher, Form No. AC-10 (landscape)

Structured data model for the form. Mirrors `data_schema` in new_india_motor_claim_form.definition.json; every leaf is
referenced by one or more `anchors` there via `{dotted.path}` placeholders (list items as `driver.authorities[0]`).

Conventions (same as every form in form_schemas/)
- Values in their natural type (date, time, Decimal, bool). Presentation is the anchors' job.
- Everything Optional; required-ness for a submission is checked by `missing_for_submission`.
- Max lengths mirror what physically fits the printed field at the minimum font size.
- Yes/No questions printed as "YES / NO" words are bool fields bound to '<field>#yes' / '<field>#no' anchors;
  Yes/No answered by writing in a box are bool fields marked "x-yes-no" in data_schema. The client ontology's
  yes/no rule finds both.

Requires: pydantic >= 2.0
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

FORM_ID = "new_india_assurance.motor_claim_form"
FORM_VERSION = "1.0.0"
Money = Optional[Decimal]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, validate_assignment=True)


def _money(desc: str):
    return Field(None, ge=0, max_digits=12, decimal_places=2, description=desc)


class OfficeUse(_Model):
    """Filled by the insurer (p1 'FOR OFFICE USE ONLY', claim / HUB file number on p2, p4, p5)."""
    claim_number: Optional[str] = Field(None, max_length=30)
    received_on: Optional[str] = Field(None, max_length=40)
    received_at: Optional[str] = Field(None, max_length=40)
    claim_form_issued_by: Optional[str] = Field(None, max_length=30)
    claim_form_issued_on: Optional[str] = Field(None, max_length=50)
    surveyor_name: Optional[str] = Field(None, max_length=70)


class Intimation(_Model):
    date: Optional[dt.date] = Field(None, description="Claim intimation date; falls back to declaration.date")
    time: Optional[dt.time] = None


class InsurerOffice(_Model):
    """The insurer office the claim goes to (p1 'To ... RO / DO / BO'); comes from the client ontology."""
    name: Optional[str] = Field(None, max_length=80)
    lines: List[str] = Field(default_factory=list, max_length=3)


class Insured(_Model):
    name: Optional[str] = Field(None, max_length=50)
    address: Optional[str] = Field(None, max_length=150, description="Address without pincode; wraps over 3 lines (p1) / 2 lines (p2)")
    pincode: Optional[str] = Field(None, pattern=r"^\d{6}$")
    mobile: Optional[str] = Field(None, pattern=r"^\d{10}$", description="10-digit Indian mobile number, no +91 prefix")


class Policy(_Model):
    number: Optional[str] = Field(None, max_length=30, description="Policy / CN No. exactly as on the policy")
    period_from: Optional[dt.date] = None
    period_to: Optional[dt.date] = None
    idv: Money = _money("IDV - Insured Declared Value, INR")


class OtherPolicy(_Model):
    """'Details of other Insurance Policy for this vehicle, If any'."""
    number: Optional[str] = Field(None, max_length=38)
    period: Optional[str] = Field(None, max_length=38)
    insurer: Optional[str] = Field(None, max_length=90)


class VehicleUse(str, Enum):
    HIRE = "hire"
    OWN_USE = "own use"


class Vehicle(_Model):
    registration_number: Optional[str] = Field(None, max_length=15)
    make: Optional[str] = Field(None, max_length=40, description="Maker's name as on the RC")
    model: Optional[str] = Field(None, max_length=40)
    mfg_year: Optional[str] = Field(None, pattern=r"^\d{4}(-\d{2})?$", description="YYYY or YYYY-MM (month-year of manufacture)")
    engine_number: Optional[str] = Field(None, max_length=25)
    chassis_number: Optional[str] = Field(None, max_length=25)
    cubic_capacity: Optional[int] = Field(None, ge=0, le=99999)
    seating_capacity: Optional[int] = Field(None, ge=0, le=99)
    laden_weight: Optional[int] = Field(None, ge=0, le=999999, description="Regd. laden weight, kg (commercial vehicles)")
    unladen_weight: Optional[int] = Field(None, ge=0, le=999999, description="Unladen weight, kg (commercial vehicles)")
    permit_type: Optional[str] = Field(None, max_length=100, description="Wraps over up to 5 lines in the Type of Permit box")
    use: Optional[VehicleUse] = Field(None, description="Hire / Own use")
    trailers_attached: Optional[bool] = None
    trailer_numbers: Optional[str] = Field(None, max_length=15)


class PoliceReport(_Model):
    reported: Optional[bool] = Field(None, description="MATTER REPORTED TO POLICE : YES / NO")
    station: Optional[str] = Field(None, max_length=40)
    fir_number: Optional[str] = Field(None, max_length=20)
    fir_date: Optional[dt.date] = None
    charges: Optional[str] = Field(None, max_length=20, description="Charges u/s (sections)")
    complainant: Optional[str] = Field(None, max_length=45, description="Name of the complainant who lodged the FIR")
    no_fir_reason: Optional[str] = Field(None, max_length=70)


class Accident(_Model):
    date: Optional[dt.date] = None
    time: Optional[dt.time] = Field(None, description="24h in data; printed as 12h + AM/PM mark")
    place: Optional[str] = Field(None, max_length=60)
    pincode: Optional[str] = Field(None, pattern=r"^\d{6}$")
    narration: Optional[str] = Field(None, max_length=600, description="Brief particulars of the accident")
    purpose_of_use: Optional[str] = Field(None, max_length=45)
    occupants_count: Optional[int] = Field(None, ge=0, le=99, description="Total No. of persons travelled")
    other_vehicle_number: Optional[str] = Field(None, max_length=15)
    vehicle_at_spot: Optional[bool] = Field(None, description="VEHILCE IS STILL AT THE SPOT - PL. ARRANGE SPOT SURVEY : YES / NO")
    spot_survey_at: Optional[str] = Field(None, max_length=60)
    police: PoliceReport = Field(default_factory=PoliceReport)


class DriverRelationship(str, Enum):
    SELF = "self"
    PAID_DRIVER = "paid_driver"
    RELATION = "relation"
    FRIEND = "friend"


class Driver(_Model):
    name: Optional[str] = Field(None, max_length=35)
    age: Optional[int] = Field(None, ge=16, le=99, description="Age at the time of accident")
    relationship: Optional[DriverRelationship] = None
    license_number: Optional[str] = Field(None, max_length=25)
    badge_number: Optional[str] = Field(None, max_length=25)
    vehicle_classes: Optional[str] = Field(None, max_length=25, description="Types of vehicles authorised to drive, e.g. LMV, MCWG")
    issuing_authority: Optional[str] = Field(None, max_length=25)
    license_expiry: Optional[dt.date] = None
    authorities: List[str] = Field(default_factory=list, max_length=4,
                                   description="Original issuing and subsequent renewing authorities, chronological")
    licence_suspended: Optional[bool] = Field(None, description="Answer written in a box",
                                              json_schema_extra={"x-yes-no": True})
    suspension_reason: Optional[str] = Field(None, max_length=100)


class PrivateVehicle(_Model):
    occupants_carried: Optional[bool] = None
    occupants_injured: Optional[bool] = None


class Commercial(_Model):
    goods_weight: Optional[str] = Field(None, max_length=12, description="Weight of goods carried (or) Empty, kg")
    goods_type: Optional[str] = Field(None, max_length=100)
    public_liability_required: Optional[bool] = None


class ThirdParty(_Model):
    injured_count: Optional[int] = Field(None, ge=0, le=999)
    death_count: Optional[int] = Field(None, ge=0, le=999)
    workman_injured: Optional[bool] = None
    workman_injured_count: Optional[int] = Field(None, ge=0, le=999)
    workman_death_count: Optional[int] = Field(None, ge=0, le=999)
    workman_wage: Optional[str] = Field(None, max_length=20)
    tppd_nature: Optional[str] = Field(None, max_length=50)
    tppd_cost: Money = _money("Approximate cost of TPPD damage, INR")


class Damage(_Model):
    inspection_place: Optional[str] = Field(None, max_length=110, description="When & where the damaged vehicle can be inspected")
    repairer_phone: Optional[str] = Field(None, pattern=r"^\d{10,12}$")
    nature: Optional[str] = Field(None, max_length=25)
    estimated_cost: Money = _money("Approximate estimated cost of repairs, INR")


class Declaration(_Model):
    date: Optional[dt.date] = None
    place: Optional[str] = Field(None, max_length=24)


class RepairVoucher(_Model):
    """p4 Repairers' settlement intimation voucher (completed by the repairer at settlement)."""
    repairer_name: Optional[str] = Field(None, max_length=45)
    amount: Money = _money("sum received, INR")
    satisfaction_date: Optional[dt.date] = None
    total_liability: Money = _money("Total amount of insurer's liability, INR")
    place: Optional[str] = Field(None, max_length=50)
    date: Optional[dt.date] = None


class BankDetails(_Model):
    """Repairer's bank account for ECS (p4). Filled for cashless claims only."""
    name: Optional[str] = Field(None, max_length=60)
    branch: Optional[str] = Field(None, max_length=60)
    account_number: Optional[str] = Field(None, max_length=30)
    ifsc: Optional[str] = Field(None, pattern=r"^[A-Z]{4}0[A-Z0-9]{6}$")


class SatisfactionVoucher(_Model):
    """p5 Form No. AC-10, signed by the insured after repairs."""
    amount: Money = _money("payment of Rs., INR")
    date: Optional[dt.date] = Field(None, description="'Dated this ... day of ... 20..'")


class Signatures(_Model):
    insured_image: Optional[str] = None
    repairer_image: Optional[str] = None


class NewIndiaMotorClaimForm(_Model):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"x-form-id": FORM_ID, "x-form-version": FORM_VERSION})

    office_use: OfficeUse = Field(default_factory=OfficeUse)
    intimation: Intimation = Field(default_factory=Intimation)
    insurer_office: InsurerOffice = Field(default_factory=InsurerOffice)
    insured: Insured = Field(default_factory=Insured)
    policy: Policy = Field(default_factory=Policy)
    other_policy: OtherPolicy = Field(default_factory=OtherPolicy)
    vehicle: Vehicle = Field(default_factory=Vehicle)
    accident: Accident = Field(default_factory=Accident)
    driver: Driver = Field(default_factory=Driver)
    private_vehicle: PrivateVehicle = Field(default_factory=PrivateVehicle)
    commercial: Commercial = Field(default_factory=Commercial)
    third_party: ThirdParty = Field(default_factory=ThirdParty)
    damage: Damage = Field(default_factory=Damage)
    declaration: Declaration = Field(default_factory=Declaration)
    repair_voucher: RepairVoucher = Field(default_factory=RepairVoucher)
    bank: BankDetails = Field(default_factory=BankDetails)
    satisfaction_voucher: SatisfactionVoucher = Field(default_factory=SatisfactionVoucher)
    signatures: Signatures = Field(default_factory=Signatures)

    def missing_for_submission(self) -> List[str]:
        """Fields the insurer expects on the intimation letter and claim form (pages 1-3)."""
        required = {
            "policy.number": self.policy.number,
            "insured.name": self.insured.name,
            "insured.address": self.insured.address,
            "insured.mobile": self.insured.mobile,
            "vehicle.registration_number": self.vehicle.registration_number,
            "accident.date": self.accident.date,
            "accident.place": self.accident.place,
            "accident.narration": self.accident.narration,
            "driver.name": self.driver.name,
            "driver.license_number": self.driver.license_number,
            "declaration.date": self.declaration.date,
        }
        missing = [k for k, v in required.items() if v in (None, "")]
        if self.accident.police.reported and not self.accident.police.station:
            missing.append("accident.police.station")
        return missing


if __name__ == "__main__":  # print the JSON Schema; keep `data_schema` in the .definition.json in sync with it
    import json
    print(json.dumps(NewIndiaMotorClaimForm.model_json_schema(), indent=2))
