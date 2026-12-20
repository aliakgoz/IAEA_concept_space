"""Paired evaluation. Relevance scores are never assertions of entailment."""

from evaluation.semantic_reference import DIGEST, ORIGINAL, PAGES, PROTOCOL, QUERIES, QUERY_VERSION, VERSION
from infrastructure.bge import MAX_TOKENS, PROFILE, RUNTIME, VERSION as MODEL_VERSION
from infrastructure.hybrid_search import approved_passages, candidate_index, fuse, graph_candidates
from infrastructure.pdf_search import search_pdf


def metrics(cases):
    positives = [case for case in cases if case["target"]]
    negatives = [case for case in cases if not case["target"]]
    scores = {}
    for channel in ("literal", "dense", "exact_dense", "sparse", "multi", "fused", "reranked", "cutoff"):
        scores[channel] = {
            "first": sum(row[channel][:1] == [row["target"]] for row in positives),
            "covered": sum(row["target"] in row[channel] for row in positives),
            "negative_returns": sum(bool(row[channel]) for row in negatives),
        }
    return dict(positive=len(positives), negative=len(negatives), channels=scores,
                overlap=sum(len(set(c["dense"]) & set(c["exact_dense"])) for c in cases),
                comparisons=sum(len(c["exact_dense"]) for c in cases))


def measure(reader, store, revision, client, model, *, transfer=False):
    if transfer:
        from evaluation import transfer_reference as reference
        queries, version, digest = reference.QUERIES, reference.VERSION, reference.DIGEST
    else:
        queries, version, digest = QUERIES, QUERY_VERSION, DIGEST
    passages = approved_passages(reader, store, revision)
    expected = {f"{i}.{j}": s for i, (_, page) in enumerate(PAGES, 1)
                for j, s in enumerate(page, 1)}
    if {k: v.text for k, v in passages.items()} != expected or MAX_TOKENS != PROTOCOL["max_tokens"]:
        raise ValueError("Unapproved input or protocol")
    evidence = {k: dict(block=str(p.block), lines=[
        dict(page=a.page, line=a.line, box=list(a.box), statement=str(a.statement.id))
        for a in p.anchors]) for k, p in passages.items()}
    literal = [[p.number for p in search_pdf(reader, store, revision, phrase).passages]
               for _, phrase, _ in queries]
    if approved_passages(reader, store, revision) != passages:
        raise ValueError("Changed input")
    rows = model.encode(list(expected.values()) + [q[1] for q in queries])
    entries = dict(zip(expected, rows[:len(expected)], strict=True))
    cases, pairs = [], []
    limit = PROTOCOL["limit"]
    with candidate_index(client, entries, model.version) as (rank, indexed):
        for i, ((group, phrase, target), embedding) in enumerate(
                zip(queries, rows[len(expected):], strict=True)):
            channels = rank(embedding, limit=limit, ef=PROTOCOL["ef"])
            graph = graph_candidates(passages, literal[i] + channels["dense"][:2])
            fused = fuse([literal[i], channels["dense"], channels["sparse"],
                          channels["multi"], graph], PROTOCOL["k"], limit)
            pairs.extend((phrase, passages[k].text) for k in fused)
            cases.append(dict(id=i+1, group=group, target=target, literal=literal[i],
                              graph=graph, fused=fused, **channels))
    if approved_passages(reader, store, revision) != passages:
        raise ValueError("Changed evidence before scoring")
    scores = iter(model.score(pairs))
    for row in cases:
        row["scores"] = {key: next(scores) for key in row["fused"]}
        row["reranked"] = sorted(row["fused"], key=lambda k: -row["scores"][k])
        row["cutoff"] = [k for k in row["reranked"][:1] if row["scores"][k] >= PROTOCOL["threshold"]]
    if next(scores, None) is not None or approved_passages(reader, store, revision) != passages:
        raise ValueError("Unmatched results or changed evidence")
    return dict(dataset=version, edition=VERSION, revision=str(revision), original=ORIGINAL.sha256, digest=digest,
                profile=PROFILE, runtime=RUNTIME, manifest=MODEL_VERSION, device=model.device,
                embedding_version=model.version, protocol=PROTOCOL, indexed=indexed, pairs=len(pairs),
                executions=[r.model_dump(mode="json") for r in model.executions],
                metrics=metrics(cases), evidence=evidence, cases=cases)
