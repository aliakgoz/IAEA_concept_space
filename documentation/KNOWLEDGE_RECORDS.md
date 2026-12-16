# Canonical knowledge records

## Source evidence

Apply migration 0003 after migrations 0001 and 0002. Migration 0003 adds typed knowledge records and preserves existing document, revision and fragment IDs. It extends the PostgreSQL outbox to carry atom changes.

Register exact text fragments through `SourceRepository.register_text_source` or `SourceArchive.register_text_source`. Register each section with its source revision, exact fragment and reading order. Register a parent before its child. A statement points to one original fragment and can identify its enclosing section. Section and statement anchors must belong to the same source revision as their parent. The original wording comes from the fragment.

`Proposition` stores subject, predicate, object, modality, negation, conditions, exceptions, quantities with units, context, scope and limitations. Its ID identifies an exact structured payload. `KnowledgeAtom` stores a proposition with evidence, linked concept IDs, origin, validation, confidence and applicability. Use a qualified atom key to give each claim a stable identity. Record evidence as supporting or counterevidence from a registered statement. A statement can support records from multiple atoms, and an atom can refer to multiple statements and concepts.

## Record and reverse a change

Register referenced concepts and source statements before saving an atom. `KnowledgeRepository.save_atom` takes the atom and an `AtomChange` with the caller's change ID, actor ID, reason and expected version. Use version zero for a new atom. The save adds one durable snapshot, its source and concept links, and one outbox message in the same transaction. Repeat the same request with its original ID to obtain the committed result. A stale expected version or divergent reuse of a change ID raises `AtomConflictError`.

Use `get_atom` to read the current or a numbered version and `atom_history` to read the links between versions. A history record identifies the prior and next version, actor, reason and time. Each version retains the proposition, original statements, origin, model reference and validation state that applied to it. `restore_atom` copies an earlier version into a new version and records the version it restored. The history, outbox and retained source evidence accompany the PostgreSQL backup.

Use an authenticated KNOWLEDGE connection and its registered principal as the atom actor. The [service guide](FOUNDATION_CHECKS.md) describes database permissions and the private index projection. User-facing derived-record authorization, concept evolution and independent review remain in the implementation plan. [Task queue](../TASK_QUEUE.json) · [Test setup](../README.md#verify-the-source-records)

## Relationship and inference records

Apply migration 0004 after migration 0003. A `Relationship` keeps one logical ID for its qualified key and one distinct ID for each stored version. Its ordered endpoints identify concepts or exact atom versions. Register it through `KnowledgeRepository.register_relationship`. Retrieve a snapshot with `get_relationship` and its version ID. Supporting evidence and counterevidence point to registered source statements. A recorded AI relationship requires a model execution reference. The relation's validation status remains independent of its origin.

Register an `Inference` with the exact versions of its premises, conclusion and any relationship used. Read the registered derivation with `get_inference`. Use `dependent_inference_ids` with an atom version and `inference_ids_using_relationship` with a relationship version to locate dependent records. PostgreSQL validates the references when it commits the record and its links. Semantic validation and automatic re-evaluation follow the ontology and consolidation stages.

## Model executions and visual maps

`register_model_execution` stores the reported model, provider, configuration, prompt version, timestamps, input and output references, token categories and decimal cost when available. Unavailable usage and cost retain null values. Each execution has a stable key. Atoms may retain an execution ID alongside their model reference. PostgreSQL checks that the referenced run has the recorded model name and version. Use `get_model_execution` to retrieve the recorded attempt. The durable budget ledger and runtime capture are later work.

Use `register_spatial_map` to store a complete visual map version and its positions in one transaction. Each position contains finite three-dimensional coordinates for one concept. The map records its semantic space and projection provenance. Use `get_spatial_map` and `spatial_positions` with the map's version ID to retrieve it. The projection engine and navigation use these records in Stage 5.
