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

Apply migration 0004 after migration 0003. A `Relationship` keeps one logical ID for its qualified key and one distinct ID for each stored version. Its ordered endpoints identify concepts or exact atom versions. Use `KnowledgeRepository.register_relationship` for initial registration or an identical retry. Use the change API below for edits. Retrieve a snapshot with `get_relationship` and its version ID. Supporting evidence and counterevidence point to registered source statements. A recorded AI relationship requires a model execution reference. The relation's validation status remains independent of its origin.

Register an `Inference` with the exact versions of its premises, conclusion and any relationship used. Read the registered derivation with `get_inference`. Use `dependent_inference_ids` with an atom version and `inference_ids_using_relationship` with a relationship version to locate dependent records. PostgreSQL validates the references when it commits the record and its links. Semantic validation and automatic re-evaluation follow the ontology and consolidation stages.

## Edit or restore a relationship

Back up the database, roles and original objects. Pause writers and apply migration 0008 as the schema owner after 0007. The migration preserves existing version IDs, evidence, dependencies and outbox references. It links each older record to its actual predecessor, even if earlier numbering has gaps. Historical requests, actors, reasons and dates that were never recorded remain unknown. To roll back, retain all new writes and reconcile them against a separately restored backup.

Use the authenticated KNOWLEDGE service. Call `save_relationship(relationship, change)` with a `RelationshipChange` containing a unique request UUID, the expected current version, the service principal UUID and a reason. Start at expected version zero. The proposed version must be one greater. PostgreSQL records the login and time. A conflicting writer must read the new state before trying a new request. An identical retry with the same request ID returns the original result. The version, evidence and outbox event commit together.

Call `restore_relationship(key, version, change)` to copy a version earlier than the expected current version. This appends a new snapshot with the selected direction, evidence, model reference and validation. Prior inferences continue to cite the exact snapshots they used. Read the ordered events with `relationship_history(key)`. Use `relationship_version(key, version)` to retrieve a snapshot.

## Review a relationship change

Set `ESKU_KNOWLEDGE_DSN` in private configuration to the connection string for the [KNOWLEDGE login](FOUNDATION_CHECKS.md#database-access). Set `VERSION_ID` to a relationship **version** UUID from an event. From the repository root, run the following command.

```sh
python -m infrastructure.review_relationship "$VERSION_ID"
```

The command reads the selected version and its predecessor in one read-only transaction. The JSON result contains the event, both snapshots and changed field names. The first snapshot has no predecessor or difference list. For older records, `legacy` identifies missing request history. Atom endpoints show their exact version's origin, validation, confidence, scope, applicability and regulatory status separately. The report includes internal account and evidence identifiers. Keep it in the authorized environment.

## Model executions and visual maps

`register_model_execution` stores the reported model, provider, configuration, prompt version, timestamps, input and output references, token categories and decimal cost when available. Unavailable usage and cost retain null values. Each execution has a stable key. Atoms may retain an execution ID alongside their model reference. PostgreSQL checks that the referenced run has the recorded model name and version. Use `get_model_execution` to retrieve the recorded attempt. The [budget ledger](DURABLE_JOBS.md) tracks reservations. Live provider dispatch is disabled.

Use `register_spatial_map` to store a complete visual map version and its positions in one transaction. Each position contains finite three-dimensional coordinates for one concept. The map records its semantic space and projection provenance. Use `get_spatial_map` and `spatial_positions` with the map's version ID to retrieve it. The projection engine and navigation use these records in Stage 5.

## Controlled English extraction

[The rule extractor](../core/source_traceability/extraction.py) accepts one short, exact UTF-8 fragment from an authorized source. The first grammar recognizes optional comma-separated scope (for), context (during) and condition (if or when), followed by one subject, modal, optional negation, verb and object. A final unless clause supplies an exception. Explicit decimal quantities retain their units and comparison wording. The grammar is intentionally narrow. Unsupported structures need review.

Use `extract_atom(source, fragment, statement)` with the registered statement. The fragment must resolve against the original bytes. The proposed atom has origin `rule_extracted`, an explicit grammar version and evidence. Verify it before use. A proposed extraction carries no expert approval.

A separate `LocalSelection` can prepare an offline nomination request only when AI processing is explicitly allowed. Source text occupies an untrusted JSON field. Tools and external routing are disabled. The response can select the given fragment or abstain. The validator rejects additional fields, duplicate keys, different identifiers and fabricated permissions. Selection triggers a fresh local parse of the complete fragment. No provider executes in this path. The [regression tests](../tests/test_extraction.py) use authored examples. Real model evaluation remains in Stage 3.
