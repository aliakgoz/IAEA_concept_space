# Project scope and identity — NROKS

**NROKS:** Nuclear and Radiation Open Knowledge Space.

**ESKU:** Evolving Semantic Knowledge Universe. ESKU is the underlying knowledge-processing architecture of NROKS. It remains domain-independent, modular and model-independent. NROKS is the application and research project. This distinction does not reduce any existing architecture requirement.

## Purpose

NROKS aims to improve access to nuclear and radiation knowledge. It identifies concepts and relationships across technical publications, even when the publications use different terminology. Users can explore a continuously developing three-dimensional knowledge space and access the original source passages.

The project covers nuclear energy, nuclear safety, nuclear security, safeguards, nuclear science, radiation protection, radiation applications, radioactive waste management and decommissioning. It is not limited to a particular facility type, technical subject or organization. These areas are examples of scope, not a fixed ontology or a mandatory classification scheme.

## Source expansion

| Priority | Sources |
|---|---|
| 1 | International Atomic Energy Agency (IAEA): Safety Standards, Safety Reports, TECDOCs, Nuclear Energy Series, Nuclear Security Series, Technical Reports Series, glossaries and other eligible public publications |
| 2 | OECD Nuclear Energy Agency (OECD-NEA), European Union (EU), European Commission and Euratom publications, and United States Nuclear Regulatory Commission (NRC) |
| 3 | International Commission on Radiological Protection (ICRP), United Nations Scientific Committee on the Effects of Atomic Radiation (UNSCEAR), WENRA and ENSREG |
| 4 | National regulatory bodies, research institutions, scientific publications and technical standards with suitable access and use rights |

IAEA is the initial corpus. Add subsequent sources progressively according to availability, rights, quality and processing resources. Priority does not restrict the ability to import eligible documents from other listed sources. The source list is not exhaustive. Do not hard-code these organizations or subject areas in the ESKU core.

## Cross-source knowledge integrity

Record the issuing organization, jurisdiction, document series, revision, applicability, authority and source location when available. Preserve differences in legal status, requirements, recommendations, terminology and technical context. Do not infer regulatory equivalence or universal applicability from semantic similarity. Preserve the distinction between original information, AI extraction, AI inference and expert verification.

Public access to a publication does not necessarily permit bulk collection, reproduction, redistribution or AI processing. Check applicable rights, terms and access restrictions before acquisition and publication of results. Store rights metadata and enforce applicable restrictions on source content and derived records. Use links and permitted excerpts when redistribution is restricted. The project source repository is public; this does not establish an open-source license for the code or an open-content license for the publications.

## Project status and independence

NROKS is an independent research initiative. It does not represent an official product, endorsement or interpretation of IAEA, OECD-NEA, EU, NRC or any other source organization. The current repository contains design and development instructions, not a validated operational system.

## Architecture baseline

ARCHITECTURE.md and MASTER_PROMPT.md define the full ESKU implementation target. Keep all existing requirement IDs, technical functions, technology selections, token controls, workflows, tests and development stages. The NROKS application scope does not prevent reuse of the ESKU architecture in other disciplines. Any additional application area requires a separate project decision; it is not a current NROKS deployment objective.
