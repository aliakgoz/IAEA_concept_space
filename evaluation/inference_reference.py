"""Self-authored development cases. Labels never enter the model or the decision function.

'hold' means neither equivalence nor conflict is established. A permission does
not establish a duty or rule one out. Distinct contexts do not prove conflict.
"""

from dataclasses import dataclass

VERSION = "english-context-probes/2"
MIN_SCORE = 0.80  # Fixed before measurement. No calibration claim.


@dataclass(frozen=True)
class Probe:
    topic: str
    left: str
    right: str
    expected: str
    # Metadata supplied separately from the sentences. No inferred jurisdiction.
    change: tuple[str, str] | None = None


CASES = (
    Probe("modal alias", "The editor shall retain the draft.", "The editor must retain the draft.", "equivalent"),
    Probe("wording", "The clerk shall record the result.", "The clerk must log the result.", "equivalent"),
    Probe("wording", "Staff should inspect the labels.", "Staff should examine the labels.", "equivalent"),
    Probe("wording", "The operator may stop the pump.", "The operator may halt the pump.", "equivalent"),
    Probe("negative paraphrase", "Drivers must not enter the tunnel.", "Drivers shall not enter the tunnel.", "equivalent"),
    Probe("decimal", "The team shall wait at least 5 minutes.", "The team must wait at least 5.0 minutes.", "equivalent"),
    Probe("condition", "If it rains, staff shall close the gate.", "If it rains, staff must close the gate.", "equivalent"),
    Probe("passive voice", "The pilot must sign the log.", "The log must be signed by the pilot.", "equivalent"),
    Probe("polarity", "The editor shall retain the draft.", "The editor shall not retain the draft.", "conflict"),
    Probe("polarity", "Staff must not use the lift.", "Staff must use the lift.", "conflict"),
    Probe("polarity", "During shutdown, the team shall open the hatch.",
          "During shutdown, the team must not open the hatch.", "conflict"),
    Probe("polarity", "If it rains, staff shall close the gate.",
          "If it rains, staff shall not close the gate.", "conflict"),
    Probe("polarity", "At Depot B, the clerk must save the receipt.",
          "At Depot B, the clerk shall not save the receipt.", "conflict"),
    Probe("polarity", "The pilot must sign the log.", "The pilot must not sign the log.", "conflict"),
    Probe("additional condition", "Staff must wear gloves.", "If it rains, staff must wear gloves.", "forward"),
    Probe("specialization", "The team shall inspect the vessel.", "The team shall inspect the vessel daily.", "reverse"),
    Probe("quantity implication", "Staff shall wait at least 20 minutes.",
          "Staff shall wait at least 5 minutes.", "forward"),
    Probe("quantity implication", "Staff shall wait at most 10 hours.",
          "Staff shall wait at most 2 hours.", "reverse"),
    Probe("permission", "The clerk may open the file.", "The clerk shall open the file.", "hold"),
    Probe("recommendation", "Staff should examine the labels.", "Staff must examine the labels.", "hold"),
    Probe("waiver", "The clerk need not sign the form.", "The clerk must not sign the form.", "hold"),
    Probe("ambiguous modal", "The clerk may not sign the form.", "The clerk shall not sign the form.", "hold"),
    Probe("actor", "The clerk shall register the change.", "The manager shall not register the change.", "hold"),
    Probe("object", "The pilot shall check the door.", "The pilot shall not check the window.", "hold"),
    Probe("site", "At Depot A, staff shall wear gloves.", "At Depot B, staff shall not wear gloves.", "hold"),
    Probe("phase", "During commissioning, staff shall start the pump.",
          "During maintenance, staff shall not start the pump.", "hold"),
    Probe("condition", "If the door is closed, staff must start the fan.",
          "If the door is open, staff must not start the fan.", "hold"),
    Probe("exception", "The clerk may open the file unless a lock applies.",
          "The clerk may open the file even if a lock applies.", "hold"),
    Probe("exception", "Staff must keep the report unless it expires.",
          "Staff must keep the report unless it is withdrawn.", "hold"),
    Probe("unit", "Staff shall wait 12 minutes.", "Staff shall wait 12 hours.", "hold"),
    Probe("case-sensitive unit", "The filter shall withstand 5 MPa.", "The filter shall withstand 5 mPa.", "hold"),
    Probe("binding", "The clerk must archive the logs for 7 days.",
          "The clerk must archive the photos for 7 days.", "hold"),
    Probe("unrelated", "The editor must sign the log.", "The driver must clean the vehicle.", "hold"),
    Probe("jurisdiction", "The editor must sign the log.", "The editor must not sign the log.", "hold",
          ("jurisdiction", "jurisdiction-b")),
    Probe("authority", "The editor must sign the log.", "The editor must sign the log.", "hold",
          ("authority", "issuer-b")),
    Probe("revision", "Staff must wear gloves.", "Staff must not wear gloves.", "hold", ("edition", "edition-b")),
    Probe("definitions", "The clerk must record the batch.", "The clerk must not record the batch.",
          "hold", ("definitions", "terms-b")),
    Probe("section", "The driver must wash the vehicle.", "The driver must not wash the vehicle.",
          "hold", ("section", "chapter-b")),
    Probe("applicability", "Staff must retain the form.", "Staff must retain the form.", "hold",
          ("applicability", "location-b")),
    Probe("regulatory status", "The pilot must sign the log.", "The pilot must sign the log.", "hold",
          ("status", "guidance")),
)
