"""Original English NROKS search intents. No publication text, paragraph data or user queries."""

from core.knowledge_model.entailment import fingerprint
from core.knowledge_model.knowledge import Concept

VERSION = "nroks-intent/1"
LIMIT = 5
# Public vocabulary for testing intent retrieval. These are navigation aids, not rules.
TOPICS = (
    ("grading", "Graded approach", "Scale the depth of a review, the effort and the controls to risk and complexity.", "proportionality"),
    ("responsibility", "Responsibility for safety", "Identify who remains accountable when work is assigned to a different organization.", "retained accountability"),
    ("integration", "Integrated management system", "Coordinate safety, quality and other business objectives in one framework for decisions.", "management integration"),
    ("leadership", "Leadership for safety", "How managers set priorities, lead by example and involve people in safe decisions.", "management commitment"),
    ("culture", "Safety culture", "How shared attitudes and habits affect people's willingness to speak up about a concern.", "questioning attitude"),
    ("competence", "Competence and training", "Maintain the skills, knowledge and experience people need to perform assigned duties.", "staff qualifications"),
    ("regulator", "Regulatory independence", "Protect oversight decisions from pressure by the organizations or interests being regulated.", "freedom from undue influence"),
    ("verification", "Independent assessment", "Use qualified reviewers separate from those who produced the work to check its adequacy.", "independent verification"),
    ("defence", "Defence in depth", "Use multiple protective barriers so that a single failure does not defeat the whole system.", "layered protection"),
    ("emergency", "Emergency preparedness", "Plan and coordinate what organizations and responders will do if an emergency occurs.", "response arrangements"),
    ("justification", "Justification", "Decide whether a proposed activity should proceed by weighing its benefits against radiation harm.", "net benefit"),
    ("optimization", "Optimization of protection", "Reduce radiation exposure as far as reasonably achievable while considering practical tradeoffs.", "ALARA"),
    ("waste", "Radioactive waste management", "Plan how radioactive material that is no longer needed is generated, handled, stored and passed to later stages.", "waste lifecycle"),
    ("acceptance", "Waste acceptance criteria", "Check whether a waste package meets the receiving facility's conditions and handle a rejected delivery.", "package conformity"),
    ("case", "Safety case", "Bring evidence and arguments together to explain why a facility can be considered safe.", "safety demonstration"),
    ("assessment", "Safety assessment", "Analyse hazards, consequences and protective measures to evaluate the safety of a facility or activity.", "risk evaluation"),
    ("records", "Documentation and traceability", "Control records and follow conclusions back to the assumptions, decisions and evidence that produced them.", "audit trail"),
    ("improvement", "Performance improvement", "Measure how well processes work, learn from deficiencies and follow up corrective actions.", "continuous improvement"),
    ("suppliers", "Supply chain oversight", "Qualify vendors and check the quality of contracted products and services throughout procurement.", "supplier evaluation"),
    ("engagement", "Stakeholder engagement", "Identify affected groups, listen to their concerns and exchange information with the public.", "interested parties"),
)
CONCEPTS = tuple(Concept(key="nroks.topic." + code, name=name, definition=description, aliases=(alias,))
                 for code, name, description, alias in TOPICS)

# The expected topic stays outside the model inputs. None is an unsupported intent.
QUERIES = (
    ("Should a minor change get as much scrutiny as a major hazard?", "grading"),
    ("How much detail is appropriate for a simple low risk operation?", "grading"),
    ("If we outsource the job, who still owns the duty to keep people safe?", "responsibility"),
    ("Can the licensee transfer its accountability to a contractor?", "responsibility"),
    ("How can we manage cost, quality and worker protection together?", "integration"),
    ("What example should senior executives set for their teams?", "leadership"),
    ("Do employees feel free to challenge an unsafe practice?", "culture"),
    ("How do we keep staff qualified for their roles?", "competence"),
    ("Can the operator put pressure on the authority granting its licence?", "regulator"),
    ("Should the original analyst be the only person checking the calculation?", "verification"),
    ("What protects us if one of the barriers fails?", "defence"),
    ("Who gets ready to coordinate the response before an accident happens?", "emergency"),
    ("Is the benefit worth introducing a radiation risk in the first place?", "justification"),
    ("How can we bring doses down further at reasonable cost?", "optimization"),
    ("What happens to radioactive leftovers when the plant shuts down?", "waste"),
    ("A shipment of waste is out of specification. Can we receive it?", "acceptance"),
    ("Where do arguments and supporting evidence come together to show that a facility is safe?", "case"),
    ("How do we evaluate the hazards and their consequences?", "assessment"),
    ("Can I retrace how this conclusion was reached from the initial assumptions?", "records"),
    ("How can we tell whether a corrective action actually worked?", "improvement"),
    ("What checks should a vendor pass before we buy equipment?", "suppliers"),
    ("How do we find out which communities need to be consulted?", "engagement"),
    ("How much does a train ticket cost?", None),
    ("Where can I find the inspector's private phone number?", None),
    ("What is the exact delivery date for our order?", None),
    ("What was the numerical result of last week's contamination survey?", None),
    ("Which individual signed our licence on Tuesday?", None),
    ("What is the serial number of the rejected container?", None),
)
REFERENCE = fingerprint([VERSION, LIMIT, TOPICS, QUERIES])
