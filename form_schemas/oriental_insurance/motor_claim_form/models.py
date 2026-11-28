"""
Oriental Insurance - Motor Claim Form (4-page packet)  |  form_id: oriental_insurance.motor_claim_form  |  v1

Structured data model for the form. Mirrors `data_schema` in oriental_motor_claim_form.definition.json;
every leaf is referenced by one or more `anchors` there via `{dotted.path}` placeholders
(list items as `third_party.occupants[0].name`).

Conventions
- Values are stored in their natural type (date, time, Decimal, bool). Presentation
  (DDMMYYYY, upper-case, 12h clock, amount in words ...) is the anchors' job, not the data's.
- Everything is Optional: extraction from user documents is partial by nature. Required-ness for a
  submission is checked separately (see `missing_for_submission`).
- Max lengths mirror the physical capacity of the printed field (comb cell counts / line widths).

Requires: pydantic >= 2.0
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

FORM_ID = "oriental_insurance.motor_claim_form"
FORM_VERSION = "1.0.0"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, validate_assignment=True)


# ---------------------------------------------------------------- page 1
class OfficeUse(_Model):
    """'FOR OFFICE USE ONLY' strip. Filled by the insurer, normally left blank."""
    date_of_inward: Optional[dt.date] = None
    claim_number: Optional[str] = Field(None, max_length=10, description="10 comb cells")


class Policy(_Model):
    number: Optional[str] = Field(None, max_length=30, description="Policy No./Cover Note No. exactly as on the policy. "
                                  "16 comb cells; longer values print as continuous centred text across the cell row")
    period_from: Optional[dt.date] = Field(None, description="Policy start date (printed only on the claim intimation, page 4)")
    period_to: Optional[dt.date] = Field(None, description="Policy end date (printed only on the claim intimation, page 4)")
    other_insurance_details: Optional[str] = Field(None, max_length=120, description="Details of other existing insurance policies for the vehicle")


class Insured(_Model):
    name: Optional[str] = Field(None, max_length=34, description="Insured name as per policy schedule (34 comb cells)")
    address: Optional[str] = Field(None, max_length=92, description="Communication address without pincode; wrapped over 3 comb rows (34+34+24 cells)")
    pincode: Optional[str] = Field(None, pattern=r"^\d{6}$")
    mobile: Optional[str] = Field(None, pattern=r"^\d{10}$", description="10-digit Indian mobile number, no +91 prefix")
    pan: Optional[str] = Field(None, pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]$", description="PAN, e.g. ABCDE1234F")
    email: Optional[str] = Field(None, max_length=34, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Vehicle(_Model):
    registration_number: Optional[str] = Field(None, max_length=15, description="e.g. TN25AB1234; spaces/hyphens are stripped when printed into 12 cells")
    financier_interest: Optional[bool] = Field(None, description="Is there any financier's interest (hypothecation) on the vehicle")


class PoliceReport(_Model):
    reported: Optional[bool] = Field(None, description="Has the incident been reported to the police")
    fir_number: Optional[str] = Field(None, max_length=30, description="FIR / GD entry number")
    fir_date: Optional[dt.date] = None
    station: Optional[str] = Field(None, max_length=40, description="Police station name")


class Accident(_Model):
    date: Optional[dt.date] = None
    time: Optional[dt.time] = Field(None, description="Local time of accident (24h in data; printed as 12h + am/pm mark)")
    place: Optional[str] = Field(None, max_length=60)
    narration: Optional[str] = Field(None, max_length=900, description="Narration of cause of accident/loss. Must not just say 'as per police report'")
    purpose_of_use: Optional[str] = Field(None, max_length=120)
    goods_carried: Optional[str] = Field(None, max_length=110, description="Nature and weight of goods (goods carrying vehicles only)")
    occupants_count: Optional[int] = Field(None, ge=0, le=99)
    police: PoliceReport = Field(default_factory=PoliceReport)


class DriverRelationship(str, Enum):
    SELF = "self"
    RELATIVE = "relative"
    FRIEND = "friend"
    PAID_DRIVER = "paid_driver"
    OTHERS = "others"


class Driver(_Model):
    name: Optional[str] = Field(None, max_length=32)
    license_number: Optional[str] = Field(None, max_length=20)
    license_expiry: Optional[dt.date] = None
    relationship: Optional[DriverRelationship] = Field(None, description="Relationship of driver to insured")
    relationship_other: Optional[str] = Field(None, max_length=60, description="Specify when relationship == 'others'")


# ---------------------------------------------------------------- page 2
class _InjuredPerson(_Model):
    name: Optional[str] = Field(None, max_length=34)
    age: Optional[int] = Field(None, ge=0, le=120)
    gender: Optional[str] = Field(None, max_length=6, description="e.g. M / F / OTHER")
    death: bool = False
    injury: bool = False
    injury_nature: Optional[str] = Field(None, max_length=26)


class Occupant(_InjuredPerson):
    """Person travelling in the insured vehicle."""
    capacity: Optional[str] = Field(None, max_length=18, description="Driver / Friend / Relative / Employee / Passenger / Others")


class NonOccupant(_InjuredPerson):
    """Person outside the insured vehicle."""
    contact: Optional[str] = Field(None, max_length=18, description="Contact details if any (phone)")


class ThirdParty(_Model):
    has_loss: Optional[bool] = Field(None, description="Did the accident result in any third-party death, injury or property damage")
    occupants: List[Occupant] = Field(default_factory=list, max_length=5)
    non_occupants: List[NonOccupant] = Field(default_factory=list, max_length=5)
    notice_served: Optional[bool] = Field(None, description="Has notice of a third party claim been served")
    witnesses: Optional[str] = Field(None, max_length=120)
    property_damage: Optional[str] = Field(None, max_length=500, description="Third party property damage details incl. other vehicle")


class Declaration(_Model):
    date: Optional[dt.date] = Field(None, description="Declaration / claim form submission date")
    place: Optional[str] = Field(None, max_length=24)


# ---------------------------------------------------------------- page 3
class SatisfactionVoucher(_Model):
    """V-55 satisfaction voucher (completed after repairs, cashless claims)."""
    repairer_name: Optional[str] = Field(None, max_length=45, description="Workshop / repairer that received the payment")
    bill_number: Optional[str] = Field(None, max_length=16)
    bill_date: Optional[dt.date] = None
    amount: Optional[Decimal] = Field(None, ge=0, max_digits=12, decimal_places=2, description="Amount paid by insurer, INR")
    amount_in_words: Optional[str] = Field(None, max_length=90, description="If absent, derived from `amount`")
    date: Optional[dt.date] = Field(None, description="'Dated this ... day of ...' on the voucher")


# ---------------------------------------------------------------- page 4
class Intimation(_Model):
    """Branch claim-intimation letter. All other cells are derived from the sections above."""
    date: Optional[dt.date] = Field(None, description="Intimation date; falls back to declaration.date")


class Signatures(_Model):
    """Paths (or data: URIs) of signature images. Leave empty to keep lines blank for wet signatures."""
    insured_image: Optional[str] = None
    repairer_image: Optional[str] = None


# ---------------------------------------------------------------- root
class MotorClaimForm(_Model):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"x-form-id": FORM_ID, "x-form-version": FORM_VERSION},
    )

    office_use: OfficeUse = Field(default_factory=OfficeUse)
    policy: Policy = Field(default_factory=Policy)
    insured: Insured = Field(default_factory=Insured)
    vehicle: Vehicle = Field(default_factory=Vehicle)
    accident: Accident = Field(default_factory=Accident)
    driver: Driver = Field(default_factory=Driver)
    third_party: ThirdParty = Field(default_factory=ThirdParty)
    declaration: Declaration = Field(default_factory=Declaration)
    satisfaction_voucher: SatisfactionVoucher = Field(default_factory=SatisfactionVoucher)
    intimation: Intimation = Field(default_factory=Intimation)
    signatures: Signatures = Field(default_factory=Signatures)

    def missing_for_submission(self) -> List[str]:
        """Fields the insurer expects on a claim form (pages 1-2). Voucher/office fields are not required."""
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
        if self.accident.police.reported and not self.accident.police.fir_number:
            missing.append("accident.police.fir_number")
        if self.driver.relationship == DriverRelationship.OTHERS and not self.driver.relationship_other:
            missing.append("driver.relationship_other")
        return missing


if __name__ == "__main__":  # print the JSON Schema; keep `data_schema` in the .definition.json in sync with it
    import json
    print(json.dumps(MotorClaimForm.model_json_schema(), indent=2))
