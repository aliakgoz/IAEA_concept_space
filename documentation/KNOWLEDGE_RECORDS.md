# Canonical knowledge records

## Source evidence

Apply migration 0003 after migrations 0001 and 0002. Migration 0003 adds typed knowledge records and preserves existing document, revision and fragment IDs. It extends the PostgreSQL outbox to carry atom changes.

Register exact text fragments through `SourceRepository.register_text_source` or `SourceArchive.register_text_source`. Register each section with its source revision, exact fragment and reading order. Register a parent before its child. A statement points to one original fragment and can identify its enclosing section. Section and statement anchors must belong to the same source revision as their parent. The original wording comes from the fragment.

`Proposition` stores subject, predicate, object, modality, negation, conditions, exceptions, quantities with units, context, scope and limitations. Its ID identifies an exact structured payload. `KnowledgeAtom` stores a proposition with evidence, linked concept IDs, origin, validation, confidence and applicability. Use a qualified atom key to give each claim a stable identity. Record evidence as supporting or counterevidence from a registered statement. A statement can support records from multiple atoms, and an atom can refer to multiple statements and concepts.

## Record and reverse a change

Register referenced concepts and source statements before saving an atom. `KnowledgeRepository.save_atom` takes the atom and an `AtomChange` with the caller's change ID, actor ID, reason and expected version. Use version zero for a new atom. The save adds one durable snapshot, its source and concept links, and one outbox message in the same transaction. Repeat the same request with its original ID to obtain the committed result. A stale expected version or divergent reuse of a change ID raises `AtomConflictError`.

Use `get_atom` to read the current or a numbered version and `atom_history` to read the links between versions. A history record identifies the prior and next version, actor, reason and time. Each version retains the proposition, original statements, origin, model reference and validation state that applied to it. `restore_atom` copies an earlier version into a new version and records the version it restored. The history, outbox and retained source evidence accompany the PostgreSQL backup.

These methods are for trusted service and development connections. Service authentication, derived-record authorization, concept evolution and independent review have their own tasks in the implementation plan. [Task queue](../TASK_QUEUE.json) · [Test setup](../README.md#verify-the-source-records)
