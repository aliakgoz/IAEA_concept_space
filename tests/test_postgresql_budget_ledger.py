from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest

from core.budget import ExternalBudget, ReservationRequest, ReservationStatus
from core.knowledge_model.execution import ExecutionCost, ExecutionOutcome, ModelExecution, TokenUsage
from core.knowledge_model.source import SourceIntegrityError
from infrastructure.postgresql.budget_ledger import BudgetDenied, BudgetLedger, BudgetStateConflict
from infrastructure.postgresql.knowledge_repository import KnowledgeRepository


def _cost(amount: str) -> ExecutionCost:
    return ExecutionCost(amount=Decimal(amount), currency="USD")


@pytest.fixture
def budget():
    return ExternalBudget(
        key="example:model-budget",
        authorized_by=uuid4(),
        provider="Example provider",
        model_name="Example model",
        model_version="1",
        token_limit=100,
        cost_limit=_cost("1.000000"),
    )


def _request(budget, key, tokens=60, amount="0.600000"):
    return ReservationRequest(
        key=key, budget_id=budget.id, estimated_tokens=tokens, estimated_cost=_cost(amount)
    )


def _execution(budget, reservation, key, *, tokens, amount, outcome):
    observed = datetime(2026, 12, 13, 12, tzinfo=UTC)
    return ModelExecution(
        key=key,
        reservation_id=reservation.id,
        provider=budget.provider,
        model_name=budget.model_name,
        model_version=budget.model_version,
        configuration_version="test-config",
        started_at=observed,
        recorded_at=observed,
        outcome=outcome,
        tokens=TokenUsage(total_tokens=tokens),
        cost=_cost(amount) if amount is not None else None,
    )


def test_external_spend_requires_an_authorized_nonzero_allowance(source_database, budget):
    request = _request(budget, "example:unauthorized-attempt")
    with psycopg.connect(source_database, autocommit=True) as connection:
        ledger = BudgetLedger(connection)
        with pytest.raises(BudgetDenied):
            ledger.reserve(request)
        assert ledger.get_reservation(request.id) is None
        assert ledger.claim_dispatch(request.id) is None

        zero = budget.model_copy(update={"token_limit": 0, "cost_limit": _cost("0")})
        ledger.register_budget(zero)
        with pytest.raises(BudgetDenied):
            ledger.reserve(request)
        assert ledger.get_reservation(request.id) is None
        assert ledger.budget_usage(zero.id).held_cost == 0


def test_competing_reservations_cannot_exceed_the_same_budget(source_database, budget):
    with psycopg.connect(source_database, autocommit=True) as connection:
        BudgetLedger(connection).register_budget(budget)
    simultaneous = Barrier(2, timeout=10)
    requests = (_request(budget, "example:attempt-a"), _request(budget, "example:attempt-b"))

    def reserve(request):
        with psycopg.connect(source_database, autocommit=True) as connection:
            simultaneous.wait()
            try:
                return BudgetLedger(connection).reserve(request)
            except BudgetDenied:
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = tuple(pool.map(reserve, requests))
    (winner,) = [result for result in results if result is not None]

    with psycopg.connect(source_database, autocommit=True) as connection:
        ledger = BudgetLedger(connection)
        assert ledger.reserve(winner.request) == winner
        with pytest.raises(SourceIntegrityError, match="Conflicting canonical record"):
            ledger.reserve(winner.request.model_copy(update={"estimated_tokens": 61}))
        assert ledger.budget_usage(budget.id).held_tokens == 60
        assert ledger.budget_usage(budget.id).held_cost == Decimal("0.600000")
        with connection.transaction():
            with pytest.raises(BudgetStateConflict, match="own committed transaction"):
                ledger.claim_dispatch(winner.request.id)
        assert ledger.claim_dispatch(winner.request.id) == budget
        assert ledger.claim_dispatch(winner.request.id) is None
        assert ledger.reserve(winner.request).status is ReservationStatus.CLAIMED


def test_release_returns_only_unclaimed_capacity(source_database, budget):
    request = _request(budget, "example:release")
    with psycopg.connect(source_database, autocommit=True) as connection:
        ledger = BudgetLedger(connection)
        ledger.register_budget(budget)
        ledger.reserve(request)
        ledger.release(request.id)
        ledger.release(request.id)
        assert ledger.get_reservation(request.id).status is ReservationStatus.RELEASED
        assert ledger.claim_dispatch(request.id) is None
        assert ledger.budget_usage(budget.id).held_tokens == 0
        assert ledger.budget_usage(budget.id).held_cost == 0
        assert ledger.reserve(_request(budget, "example:later")).status is ReservationStatus.RESERVED


def test_unknown_execution_keeps_capacity_held_until_recorded_reconciliation(
    source_database, restore_database, budget
):
    request = _request(budget, "example:execution-attempt")
    unknown = _execution(
        budget, request, "example:unknown-observation",
        tokens=None, amount=None, outcome=ExecutionOutcome.UNKNOWN,
    )
    measured = _execution(
        budget, request, "example:measured-observation",
        tokens=125, amount="1.250050", outcome=ExecutionOutcome.SUCCEEDED,
    )
    queued = _request(budget, "example:planned-attempt", tokens=30, amount="0.300000")
    with psycopg.connect(source_database, autocommit=True) as connection:
        ledger = BudgetLedger(connection)
        ledger.register_budget(budget)
        ledger.reserve(request)
        assert ledger.claim_dispatch(request.id) == budget
        ledger.reserve(queued)
        with pytest.raises(BudgetStateConflict, match="unclaimed"):
            ledger.release(request.id)
        model_store = KnowledgeRepository(connection)
        model_store.register_model_execution(unknown)
        assert ledger.reconcile(request.id, unknown.id).status is ReservationStatus.CLAIMED
        assert ledger.budget_usage(budget.id).held_tokens == 90
        assert ledger.budget_usage(budget.id).charged_tokens == 0
        with pytest.raises(BudgetStateConflict, match="claimed"):
            ledger.reconcile(queued.id, unknown.id)
        model_store.register_model_execution(measured)

    with psycopg.connect(restore_database(source_database), autocommit=True) as connection:
        ledger = BudgetLedger(connection)
        assert ledger.get_reservation(request.id).status is ReservationStatus.CLAIMED
        assert ledger.claim_dispatch(request.id) is None
        assert ledger.budget_usage(budget.id).held_tokens == 90
        settled = ledger.reconcile(request.id, measured.id)
        assert ledger.reconcile(request.id, measured.id) == settled
        assert settled.status is ReservationStatus.SETTLED
        usage = ledger.budget_usage(budget.id)
        assert usage.held_tokens == 30
        assert usage.held_cost == Decimal("0.300000")
        assert usage.charged_tokens == 125
        assert usage.charged_cost == Decimal("1.250050")
        assert ledger.claim_dispatch(queued.id) is None
        with pytest.raises(BudgetDenied):
            ledger.reserve(_request(budget, "example:over-limit"))


def test_migration_keeps_previous_model_execution_records(create_database, source_migrations, budget):
    observed = datetime(2026, 12, 13, 12, tzinfo=UTC)
    execution = ModelExecution(
        key="example:legacy-observation", provider=budget.provider, model_name=budget.model_name,
        model_version=budget.model_version, configuration_version="test-config",
        started_at=observed, recorded_at=observed, outcome=ExecutionOutcome.SUCCEEDED,
        tokens=TokenUsage(input_tokens=8), cost=_cost("0.003000"),
    )
    with psycopg.connect(create_database(), autocommit=True) as connection:
        for migration in source_migrations[:4]:
            connection.execute(migration)
        repository = KnowledgeRepository(connection)
        repository.register_model_execution(execution)
        connection.execute(
            """
            UPDATE esku.model_execution
            SET record = (record - 'reservation_id') #- '{tokens,total_tokens}'
            WHERE id = %s
            """,
            (execution.id,),
        )
        for migration in source_migrations[4:]:
            connection.execute(migration)
        assert repository.get_model_execution(execution.id) == execution
