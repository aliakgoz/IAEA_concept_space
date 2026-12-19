# Evolving Semantic Knowledge Universe (ESKU)

The [English-only policy](PROJECT_SCOPE.md#language-policy) applies across the application and processing pipeline. Preserve original provenance. Language metadata identifies the reviewed edition and must never authorize another edition.
## System Architecture and Technical Description

**Baseline:** 1.1 — proposed reference design for NROKS, not an implemented or validated system.

NROKS (Nuclear and Radiation Open Knowledge Space) is the project. ESKU is its underlying knowledge-processing architecture. See PROJECT_SCOPE.md for the application scope and source policy. The core architecture remains domain-independent.

This document uses simplified technical English principles (ASD-STE100-oriented). Full dictionary compliance has not been verified. Technical names, identifiers and equations retain their specific meanings.

## 1. Purpose

ESKU collects, analyzes, organizes and connects knowledge from documents. It identifies concepts even when documents use different words. It distinguishes statements that use similar words but have different meanings.

The system develops its own knowledge structure. It does not use a fixed list of subjects. Each new document can add knowledge, create concepts or change relationships. The system also improves existing knowledge when no new documents are available.

Users explore a three-dimensional (3D) knowledge space. They can search for concepts, move between them and open the exact source information. The initial NROKS collection consists of eligible public IAEA publications. It subsequently includes nuclear and radiation publications from other organizations. The ESKU architecture remains reusable across languages and technical disciplines.

## 2. Design objectives

- Acquire knowledge continuously and incrementally.
- Discover concepts and relationships automatically, including implicit relationships across disciplines.
- Develop a dynamic ontology and multiple levels of abstraction.
- Preserve source meaning, conditions, context and authority.
- Use external permanent memory and interchangeable AI models.
- Control token consumption, cost and computing resources. Distribute work over time.
- Provide durable, recoverable, auditable and reversible processes.
- Provide 3D concept navigation, hybrid search and direct source access.
- Validate information and measure knowledge quality continuously.
- Support local operation and future distributed operation without a fixed domain or corpus-size limit in the data model.

Actual capacity depends on available resources. Perfect accuracy and unlimited practical capacity are not guaranteed.

## 3. General system architecture

Seven logical layers operate together. They can use separate computing resources. The modules have defined interfaces and can change independently.

```mermaid
flowchart TB
 U[7 User interface: 3D explorer, 2D graph, source viewer, dashboard]
 Q[6 Knowledge access: hybrid retrieval, graph paths, reasoning]
 S[5 Persistent storage: PostgreSQL, Neo4j, Qdrant, object storage]
 E[4 Knowledge evolution: discovery, abstraction, consolidation, validation]
 A[3 Semantic analysis: embeddings, NLI, LLMs]
 W[2 Process management: Temporal, budgets, router, task queues]
 D[1 Document acquisition: import, parse, revisions]
 U <--> Q
 Q <--> S
 E <--> S
 A <--> E
 W --> A
 W --> E
 D --> W
 D --> S
```

PostgreSQL is the canonical store for structured records. Original files are stored in object storage. Neo4j and Qdrant provide rebuildable search representations. Temporal controls durable processing. The interactive query path is independent of background processing budgets.

## 4. Document acquisition

### 4.1 Input

Accept PDF, DOCX, HTML, XML, plain text and other formats through adapters. Support standards, regulations, reports, scientific publications, manuals, engineering specifications, management documents and web pages. Provide manual upload, batch import, directory monitoring and configurable source monitoring. Check for new publications and revisions. Do not require a predefined subject classification.

### 4.2 Identification

Assign stable document and revision identifiers. Calculate content hashes to detect duplicates. Record title, author, publisher, date, revision, language, source URL, access rights and regulatory status. Preserve original files without changes.

### 4.3 Parsing

Use Docling as the initial parser. Identify sections, paragraphs, sentences, tables, figures, equations, footnotes and references. Use OCR only when necessary. Keep reading order, page number, original paragraph number, bounding boxes, coordinate system, character offsets and parent section. Record parser version and extraction quality. Preserve exact source text. Support many-to-many connections between fragments and knowledge atoms.

### 4.4 Revision control

Compare new revisions with previous revisions. Identify added, modified and deleted fragments. Find affected atoms, concepts, relationships and inferences. Reprocess affected records without unnecessary reprocessing of unchanged records. Retain earlier revisions, citations and historical applicability. A superseded statement must not silently become current guidance.

## 5. Knowledge representation

### 5.1 Levels of abstraction

The levels are illustrative, not a fixed hierarchy: source fragment → knowledge atom → concept → meta-concept → fundamental principle. Concepts can have multiple parents and any necessary number of levels. Use a graph, not a rigid tree.

### 5.2 Source fragments

A source fragment is an immutable reference to original information: a sentence, paragraph, table, figure or equation. It has a stable identifier and an exact source location.

### 5.3 Semantic Knowledge Atom

A knowledge atom represents a proposition with its context. A fragment can support many atoms. Many fragments can support one atom. An atom can relate to many concepts. Keep subject, predicate, object, conditions, scope, exceptions, negation, quantities, units, modality, context, limitations, original evidence and validation status. Distinguish requirements, recommendations, permissions and descriptive statements. Do not merge atoms solely because their words or vectors are similar.

```json
{
  "id": "KA-example",
  "proposition": {"subject":"Safety systems","predicate":"maintain functionality","object":null,"condition":"During external flooding","modality":"shall","negated":false},
  "source_refs":[{"document_id":"DOC-example","revision_id":"REV-example","fragment_id":"FRG-example"}],
  "concept_ids":["C-example"],
  "origin":"ai_extracted",
  "validation_status":"proposed"
}
```

### 5.4 Example

“The design shall protect safety systems against external flooding.” “Water ingress should not cause a loss of safety functions.” “The facility should maintain its safety functions during inundation.” These illustrative statements can relate to protection of safety functions against external flooding. They are not equivalent obligations. They are not IAEA quotations.

## 6. Semantic analysis

### 6.1 Embeddings

Generate versioned dense, sparse and multi-vector representations where supported. Represent source fragments, atoms and concepts. Use cosine similarity and approximate nearest-neighbor retrieval to select candidates. Use local models by default. Keep the source and the model version so that vectors can be regenerated. Support migration between embedding spaces without loss of knowledge.

### 6.2 Relationship analysis

Use hybrid retrieval, cross-encoder reranking, natural language inference (NLI), LLMs and deterministic checks. Semantic proximity is not proof of equivalence. For example, “shall be considered” and “need not be considered” can have similar vectors and different obligations.

Support directed, typed and conditional relationships: EQUIVALENT_TO, SIMILAR_TO, SUPPORTS, CONTRADICTS, DEPENDS_ON, IMPLEMENTS, ELABORATES, SPECIALIZES, GENERALIZES, COMPLEMENTS, CAUSES, MITIGATES, SAME_OBJECTIVE, ANALOGOUS_TO, PART_OF, IS_A, REFERENCES, DERIVED_FROM, APPLIES_TO. Permit proposed new relation types after checks of their meaning and logical properties.

Each relation stores source and target, type, direction, scope, supporting and contrary evidence, confidence, validation state, model version and history. Do not apply transitivity to a type that does not support it. Do not assert causal relationships without evidence.

### 6.3 NLI and context

Use NLI for entailment, contradiction and neutrality. Use two-way entailment and applicability checks before proposing equivalence. Evaluate surrounding sections, definitions, scope, exceptions, revision and modality. Do not classify statements as contradictory solely because their conditions differ.

## 7. Dynamic concept development

### 7.1 Meta-ontology

Start with a minimal domain-independent meta-ontology: Document, Revision, Section, Source Fragment, Statement, Proposition, Knowledge Atom, Concept, Meta-concept, Relationship, Condition, Evidence, Inference, Validation Record, Knowledge Event, Model Execution Record and Spatial Representation. Do not hard-code nuclear engineering concepts into the core.

### 7.2 Discovery

Combine embedding clustering, graph community detection and LLM abstraction. HDBSCAN, BERTopic, igraph and Leiden are initial tools. A statistical cluster is a candidate, not a valid concept by itself. Identify aliases, homonyms and different senses of a term. Store stable IDs, names, alternative names, definitions, vectors, parent and child concepts, links, evidence, counterevidence, history and validation status.

### 7.3 Evolution operations

Support create, match, extend, merge, split, abstract, relate, revise, deprecate, restore and revalidate. Record the evidence and reason for each change. Retain old identifiers and redirects after a merge. Support reversal. Avoid uncontrolled duplication. A concept may have multiple parents. Allow a previously accepted structure to change when new evidence appears.

### 7.4 Abstraction and cross-domain discovery

Identify general principles from functions, objectives, mechanisms, causal patterns and logical structures. For example, physical separation, fault isolation and independent verification can support a proposed general principle of limiting failure propagation. They are not necessarily equivalent. Search for connections between distant regions through structural similarity, shared objectives, graph paths and controlled exploratory sampling. Label proposed applications in new domains as research hypotheses until assessed.

## 8. Continuous knowledge acquisition

Maintain two coordinated cycles: acquisition of new documents and consolidation of existing knowledge. The update function is K(t+1)=F(K(t),D(t+1)). Consolidation is K'(t)=G(K(t)).

```mermaid
flowchart TD
 D[Acquire document] --> P[Parse and identify revisions]
 P --> K[Extract atoms and source anchors]
 K --> S[Calculate semantic representations]
 S --> C[Identify and match concepts]
 C --> R[Discover relationships]
 R --> V[Validate]
 V --> U[Commit versioned knowledge]
 U --> M[Update spatial map and indexes]
 U --> G[Consolidate, abstract and explore]
 G --> V
```

Keep each step's durable results. Resume from checkpoints. Process new and affected items incrementally. Schedule periodic global analysis when necessary. Keep the knowledge available while updates run. Consolidation finds duplicates, incomplete concepts, errors, contradictions and new abstractions. Exploration searches beyond high-similarity candidates. Limit recursive job generation. Reduce dependence on ingestion order by periodic reevaluation and order-permutation tests.

## 9. AI resource and token management

### 9.1 Permanent memory and task decomposition

An LLM is a processing component, not permanent memory. Store source records, atoms, relationships, intermediate results and model outputs in persistent storage. Retrieve only the context necessary for a task. Keep source evidence available; do not repeatedly summarize summaries until details disappear. Split tasks that exceed model context limits. Store structured output with schema validation.

### 9.2 Multi-level processing

| Level | Method | Function |
|---|---|---|
| 0 | Deterministic algorithms | Hashes, graph search, statistics, clustering, rules |
| 1 | Local embeddings, classifiers and rerankers | Candidate selection and similarity |
| 2 | Local or low-cost LLM | Routine extraction and classification |
| 3 | Advanced reasoning LLM | Difficult relations, abstractions, conflicts, critical validation |

Use the least costly method that meets quality requirements. Escalate when necessary. Use model adapters and a model router. Select models according to complexity, expected quality, budget, resources and privacy. Version prompts, configurations and models. Local processing uses hardware and electricity even without external API fees.

### 9.3 Candidate selection

For n items, exhaustive unique pairs = n(n−1)/2. One million items give approximately 500 billion pairs. A possible funnel selects 50 candidates per atom (≤50 million directed pairs), then five (≤5 million), then 500,000 local LLM tasks and 25,000 advanced tasks. These are illustrative assumptions, not benchmarks. Use additional exploratory sampling for relationships that similarity retrieval misses.

### 9.4 Budgets and time distribution

Control limits per provider, model, request, minute, hour, day and month. Track input, output, cached and other billable tokens when reported; track actual costs, reservations, reconciliation, concurrency and rate limits. Reserve budget before dispatch. Defer work persistently when limits are reached. Continue local tasks when allowed. Use asynchronous batch APIs where appropriate and supported. Reserve resources for interactive queries separately from autonomous work.

Cache results using input hashes, model versions, prompt versions and configuration. Invalidate affected results when dependencies change. Do not send the complete corpus or graph to an LLM. Time distribution does not increase context length or eliminate total token use.

Illustrative planning: raw tokens = document count × mean document tokens. Estimated external tokens = raw tokens × analysis multiplier × external processing share. Minimum days = ceil(external tokens / daily budget). Example: 1,000 × 30,000 × 3 × 20% = 18 million external tokens; at 2 million/day the theoretical minimum is 9 days. Actual duration and cost require measurement.

An example daily allocation is 35% ingestion, 25% discovery, 20% consolidation, 15% validation and 5% interactive requests. This is configurable, not a fixed operating rule.

### 9.5 Priority and recovery

Each job stores a unique ID, input and output references, required context, dependencies, resource estimates, priority, completion criteria, status and retry policy. Use Temporal. Support checkpoints, retry, pause, resume, cancellation and dead-letter handling. Make operations idempotent. Keep completed work and pending tasks after restart.

Example priority P=(w1*N+w2*U+w3*I+w4*D+w5*A)/(epsilon+C): novelty, uncertainty, information gain, demand, age and estimated cost. Include technical importance. Calibrate weights, reserve capacity and prevent starvation under sustainable load. Do not create unbounded recursive jobs.

## 10. Knowledge storage

| Store | Function |
|---|---|
| PostgreSQL | Canonical structured records, configuration, jobs, validation, events |
| Neo4j | Rebuildable graph representation, graph queries |
| Qdrant | Rebuildable versioned vector representation and hybrid retrieval |
| S3-compatible object storage (MinIO initially) | Original documents and large intermediate artifacts |
| Redis | Non-authoritative cache |

Use shared stable identifiers. Use an event log/event sourcing and transactional outbox or an equivalent reliable mechanism for synchronization. Record before and after states, evidence, reason, model and validation. Make updates and reversals auditable. Rebuild derived indexes from canonical data. Use migrations, backups, restore tests and integrity checks. Never use a temporary cache or model context as the only record of knowledge.

## 11. Semantic knowledge space

### 11.1 Two spaces

Maintain a high-dimensional semantic space (e.g. 1024 dimensions for the initial model) and a 3D visual projection. Search in the original vector and graph spaces. Do not use visual distance as evidence of equivalence or exact semantic distance.

### 11.2 Projection and stability

Use UMAP initially. Place new concepts in the existing map where possible. Use reference anchors, alignment (e.g. Procrustes), graph layout and controlled global optimization. Maintain versioned maps. Minimize unnecessary movement.

Example objective L=alpha*L_semantic+beta*L_graph+gamma*L_stability. Calibrate coefficients with actual data. Automatically discover regions and subregions rather than use fixed domain categories.

## 12. User interface

### 12.1 Knowledge Universe Explorer

Use an interactive 3D scene with rotation, pan, zoom, free movement, focus, smooth transitions, search-to-node navigation, graph navigation, history, bookmarks, deep links, single and multiple selection, filters, legends and full screen. Provide keyboard-accessible controls and a 2D alternative.

### 12.2 Visual encoding

Regions represent discovered knowledge areas; clusters represent related concepts; nodes represent concepts; edges represent typed relationships. Color represents communities, size a selectable importance metric, brightness query relevance and dashed edges unverified relations. Provide an explicit legend. Avoid treating node size as authority or evidence of truth.

### 12.3 Semantic zoom and rendering

Show universe → region → concept network → knowledge atoms and source fragments as the user zooms. Use spatial indexing, aggregation, level of detail, progressive loading, GPU instancing and culling. Do not render all graph objects at full detail. Preserve stable navigation and IDs.

### 12.4 Concept panel

Show name, definition, aliases, parent/child and related concepts, relation types and evidence, atoms, documents, source fragments, conditions, validation, confidence, contradictions, knowledge gaps, creation details and evolution history. Permit direct navigation to any related concept and inspection of the source evidence.

### 12.5 Concept paths and alternative views

Find paths between selected concepts. Show intermediate nodes, direction, conditions, evidence and relationship type for every segment. A graph path is not necessarily a logical conclusion. Provide semantic, relationship, hierarchy, document, evolution, evidence, validation and contradiction views. A 2D view is available for detailed graph analysis.

## 13. Knowledge search

Use exact keyword, dense, sparse, multi-vector and graph retrieval with reranking. Support exact references, semantic, concept, document, relationship, graph path, hierarchical, analogical, contradiction, gap and natural-language searches. Include search filters for scope, revision, source, language and validation. Combine rankings and show evidence. A missing result is not proof that information does not exist.

An example query is “Prevention of simultaneous failures in independent systems.” Related candidates can include common cause failure, independence, redundancy and diversity. They require verification against sources.

The AI assistant retrieves relevant records and evidence, answers with exact source references, distinguishes inference from source text and reports uncertainty or missing evidence. It must not substitute unsupported generated answers for evidence.

## 14. Source document access

Use PDF.js for original PDFs. Link each atom and relation to exact revision, page, section, paragraph, character offsets, bounding boxes and original source. Open and highlight the applicable text, table, figure or equation. Show surrounding context. Provide side-by-side source and revision comparisons. Maintain stable source links through ontology changes. Distinguish explicit document cross-references from AI-proposed relationships. For non-PDF sources, use suitable viewers and stable anchors.

## 15. Knowledge quality and validation

Maintain separate origin and validation properties: original source, AI extraction and AI inference are origins; proposed, checked, expert verified, rejected, superseded and invalidated are example statuses. Do not equate AI confidence with correctness. Apply schema, evidence, semantic, logical and scope checks. Use independent models or expert review for uncertain or important results. Expert verification does not make an AI interpretation an official interpretation of any source organization.

Preserve conflicting records; examine context, definitions, revision and applicability before classifying contradictions. Track inference dependencies. If a record is wrong, find, invalidate or revalidate dependent results. Limit use of unverified claims in downstream reasoning. Record decisions and allow reversal. Preserve regulatory status, requirements versus guidance and historical scope. Test ingestion-order dependence. Do not use absence of a relation as evidence of nonexistence.

## 16. Operation and monitoring

Acquisition, extraction, discovery, consolidation, validation and spatial updates can run concurrently within budgets. If no new documents are available, consolidation and exploration can continue. Administrators can pause, resume, retry and change authorized budgets, priorities and model settings.

Show real document/revision counts, pending and completed jobs, atoms, concepts, relations, validation coverage, failures, growth, tokens, costs, GPU/CPU/RAM/storage, processing rates and search/model performance. Record each model execution with time, model, token categories, cost, input/output references and versions. Never present mock metrics as actual measurements.

## 17. Selected technologies

| Component | Initial reference selection |
|---|---|
| Primary language / API | Python / FastAPI |
| Frontend | React, TypeScript, Next.js |
| 3D | Three.js, React Three Fiber, 3d-force-graph |
| Large-scale 2D | Cosmos.gl |
| Parser / viewer | Docling / PDF.js |
| Graph / vector / canonical data | Neo4j / Qdrant / PostgreSQL |
| Object storage / cache | S3-compatible MinIO / Redis |
| Workflow | Temporal |
| Embedding / reranking | BGE-M3 / BGE-reranker-v2-m3 |
| Local inference / external | vLLM / OpenAI API and other adapters |
| Gateway / resource management | LiteLLM / custom resource manager |
| Clustering / graph analytics | HDBSCAN, BERTopic / igraph, Leiden |
| Spatial / numerical | UMAP / NumPy, SciPy |
| Data validation | Pydantic and deterministic checks |
| Ontology interchange / provenance | RDF, OWL, SKOS / W3C PROV-O |
| AI observability / monitoring | Langfuse / Prometheus, Grafana |
| Deployment | Docker Compose initially, Kubernetes when justified |
| Tests | Pytest, Playwright |

Verify versions, licenses, compatibility and maintenance before pinning dependencies. The stack is a reference choice, not a claim that every combination is tested. Use common interfaces and controlled model migrations. Use local-only processing for restricted data. Distribute workers and storage when load requires it. Do not introduce unnecessary microservices or Kubernetes at the start.

## 18. Hardware and deployment

Initial planning estimates, not measured minimums:

| Component | Development | Workstation | Distributed |
|---|---:|---:|---:|
| CPU cores | 8 | 16–32 | Multiple servers |
| RAM | 32 GB | 128 GB | 256 GB+ |
| GPU VRAM | 12–16 GB | 24–48 GB | Multiple GPUs |
| NVMe | 1 TB | 4 TB | 10 TB+ |

Use GPU workers for embeddings, reranking and local LLM inference. Allocate resources according to actual hardware. Support CPU fallback when suitable. Measure capacity and throughput. Storage grows with source files, history, vectors and graph records. Back up canonical data and source files.

## 19. Software organization

Use a modular application initially. The core knowledge model and meta-ontology are independent of the AI providers and UI. Suggested future layout:

```text
apps/{universe-explorer,document-viewer,admin-dashboard}/
core/{knowledge-model,meta-ontology,source-traceability,event-store,version-control}/
engines/{document-acquisition,document-parser,embedding-engine,knowledge-extraction,
  concept-engine,relationship-engine,ontology-engine,abstraction-engine,
  exploration-engine,consolidation-engine,validation-engine,spatial-engine,search-engine}/
ai/{model-gateway,model-router,local-models,external-models}/
workflows/{document-processing,knowledge-evolution,resource-management,task-scheduling}/
infrastructure/{postgresql,neo4j,qdrant,temporal,object-storage,monitoring}/
evaluation/
tests/
documentation/
docker-compose.yml
```

Do not create empty modules and claim implementation. Implement real, testable functionality in successive stages.

## 20. Performance and evaluation

Measure concept identification precision and recall, semantic matching, relation accuracy, abstraction quality, contradiction accuracy, logical consistency, redundancy, source coverage/anchor accuracy, cross-domain connections, retention, ingestion-order dependence and spatial stability. Measure search precision, recall, ranking and latency. Measure tokens per document/concept/relation, cost per verified result, cache reuse, local processing share, completion rates, queue time and throughput. Measure interface performance and hardware capacity.

Use independent expert-verified evaluation data from multiple disciplines, including different wording of equivalent ideas and similar wording with different meanings. Compare successive knowledge versions; growth in counts is not evidence of quality. Test migrations, restart recovery, invalidation, rollback and source links.

## 21. Development strategy

Implement progressively without reducing final scope: foundation; document processing; semantic intelligence; dynamic concept discovery; 3D explorer and source viewer; autonomous resource management; consolidation and cross-domain exploration; advanced validation/security/monitoring; production evaluation. Implement basic security, resource management, provenance and tests from the start. Keep the system executable at each stage.

## 22. Long-term operation

Acquisition increases knowledge coverage. Consolidation improves organization, consistency and quality. Both continue during the operating life. Maintain model independence, backups, version histories, operational limits and quality gates. Do not silently discard unsupported or incomplete requirements.

## 23. Long-term application

Begin with eligible IAEA Safety Standards, Safety Reports, TECDOCs, Nuclear Energy Series and other public IAEA publications. Expand NROKS to OECD-NEA, EU/Euratom, NRC, ICRP, UNSCEAR, WENRA, ENSREG, national regulators and research institutions. Use PROJECT_SCOPE.md for source priorities, applicability and rights controls. The same ESKU engine can process other disciplines without changes to the core. Cross-domain applications are hypotheses until validated.

## 24. Final architecture summary

The core is semantic knowledge atoms, a dynamic ontology, a versioned knowledge graph and high-dimensional vectors. Incremental acquisition and consolidation use persistent, budget-controlled workflows. Search combines vector, lexical and graph methods. The 3D explorer uses a separate stable spatial projection. Each result links to original evidence. Deployment is local-first, distributed-ready and model-independent. Validation, provenance and rollback protect long-term knowledge.

## 25. System vision

The primary product is the accumulated, connected, traceable and machine-interpretable knowledge structure, not a chatbot, LLM or graphical interface. New documents and better models can improve this structure without loss of earlier knowledge. The system is an open-ended knowledge infrastructure, not a fixed-topic classification product.

## Appendix A — Security and information protection

Use authentication, authorization, audit logging and secure configuration. Keep secrets out of source code. Enforce access rights on original files and derived records, graph edges, vectors, caches, queries and model requests. Treat imported content as untrusted data. Prevent prompt injection, unsafe parsing and unauthorized tool actions. Use restricted local-only processing as configured. Define retention/deletion rules and preserve audit integrity. Review document rights and software licenses. Default to least privilege. Do not make external calls with restricted information without authorization.

## Appendix B — Original design decisions and limitations

The reference architecture is deliberately domain-independent. It is not limited to an external hazards pilot. GraphRAG may be a retrieval technique, not the core ontology or workflow engine. The 3D interface must be functional, not only a mockup. All numerical examples, diagram connections, hardware estimates and sample statements are illustrative. No actual corpus benchmark, model validation or production deployment has yet occurred. Full STE conformity requires separate dictionary review. Changes to the baseline require a recorded decision and approval for material changes.
