"""Reserve and reconcile explicitly authorized external budgets in PostgreSQL."""

from decimal import Decimal
from uuid import UUID

from psycopg import Connection
from psycopg.pq import TransactionStatus

from core.budget import BudgetUsage, ExternalBudget, Reservation, ReservationRequest, ReservationStatus
from core.knowledge_model.execution import ExecutionOutcome, ModelExecution
from core.knowledge_model.source import SourceIntegrityError
from infrastructure.postgresql.records import insert_record, read_record


class BudgetDenied(PermissionError):
    """The requested reservation has no sufficient authorized budget."""


class BudgetStateConflict(ValueError):
    """The request conflicts with a stored reservation or execution."""


class BudgetLedger:
    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def register_budget(self, budget: ExternalBudget) -> None:
        """Record an explicit authorization from the trusted budget administrator."""
        budget = ExternalBudget.model_validate_json(budget.model_dump_json())
        insert_record(self._connection, "external_budget", budget)

    def reserve(self, request: ReservationRequest) -> Reservation:
        request = ReservationRequest.model_validate_json(request.model_dump_json())
        with self._connection.transaction():
            budget = read_record(self._connection, "external_budget", ExternalBudget, request.budget_id)
            if budget is None or budget.cost_limit.currency != request.estimated_cost.currency:
                raise BudgetDenied("No authorized external budget in the requested currency")
            if not insert_record(self._connection, "budget_reservation", request):
                return self._require_reservation(request.id)

            tokens = request.estimated_tokens
            amount = request.estimated_cost.amount
            changed = self._connection.execute(
                """
                UPDATE esku.external_budget
                SET held_tokens = held_tokens + %s, held_cost = held_cost + %s
                WHERE id = %s AND charged_tokens + held_tokens + %s <= token_limit
                  AND charged_cost + held_cost + %s <= cost_limit
                """,
                (tokens, amount, request.budget_id, tokens, amount),
            )
            if changed.rowcount != 1:
                raise BudgetDenied("External budget cannot cover the requested reservation")
            return Reservation(request=request, status=ReservationStatus.RESERVED)

    def claim_dispatch(self, reservation_id: UUID) -> ExternalBudget | None:
        """Consume the attempt's single dispatch claim and return its authorized target."""
        if self._connection.info.transaction_status is not TransactionStatus.IDLE:
            raise BudgetStateConflict("A dispatch claim requires its own committed transaction")
        with self._connection.transaction():
            reservation = self._read_reservation(reservation_id, lock=True)
            if reservation is None or reservation.status is not ReservationStatus.RESERVED:
                return None
            budget_id = reservation.request.budget_id
            eligible = self._connection.execute(
                """
                SELECT 1 FROM esku.external_budget
                WHERE id = %s AND charged_tokens + held_tokens <= token_limit
                  AND charged_cost + held_cost <= cost_limit
                FOR NO KEY UPDATE
                """,
                (budget_id,),
            ).fetchone()
            if eligible is None:
                return None
            budget = read_record(self._connection, "external_budget", ExternalBudget, budget_id)
            self._connection.execute(
                """
                UPDATE esku.budget_reservation
                SET status = 'claimed', claimed_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (reservation_id,),
            )
            return budget

    def release(self, reservation_id: UUID) -> None:
        with self._connection.transaction():
            reservation = self._require_reservation(reservation_id, lock=True)
            if reservation.status is ReservationStatus.RELEASED:
                return
            if reservation.status is not ReservationStatus.RESERVED:
                raise BudgetStateConflict("Only an unclaimed reservation can be released")
            self._close(reservation, ReservationStatus.RELEASED)

    def reconcile(self, reservation_id: UUID, execution_id: UUID) -> Reservation:
        with self._connection.transaction():
            reservation = self._require_reservation(reservation_id, lock=True)
            if reservation.status is ReservationStatus.SETTLED and reservation.execution_id == execution_id:
                return reservation
            if reservation.status is not ReservationStatus.CLAIMED:
                raise BudgetStateConflict("Reconciliation requires a claimed reservation")

            request = reservation.request
            execution = read_record(self._connection, "model_execution", ModelExecution, execution_id)
            budget = read_record(self._connection, "external_budget", ExternalBudget, request.budget_id)
            if execution is None or execution.reservation_id != request.id or budget is None:
                raise BudgetStateConflict("The execution does not refer to this reservation")
            if (execution.provider, execution.model_name, execution.model_version) != (
                budget.provider, budget.model_name, budget.model_version,
            ):
                raise BudgetStateConflict("The execution does not match the authorized model")
            if execution.cost is not None and execution.cost.currency != budget.cost_limit.currency:
                raise BudgetStateConflict("The execution cost has the wrong currency")

            tokens = execution.tokens.total_tokens if execution.tokens is not None else None
            if execution.outcome is ExecutionOutcome.UNKNOWN or execution.cost is None or tokens is None:
                return reservation
            self._close(
                reservation, ReservationStatus.SETTLED, execution_id, tokens, execution.cost.amount
            )
            return Reservation(
                request=request, status=ReservationStatus.SETTLED, execution_id=execution_id
            )

    def get_reservation(self, reservation_id: UUID) -> Reservation | None:
        return self._read_reservation(reservation_id, lock=False)

    def budget_usage(self, budget_id: UUID) -> BudgetUsage | None:
        row = self._connection.execute(
            """
            SELECT held_tokens, held_cost, charged_tokens, charged_cost
            FROM esku.external_budget WHERE id = %s
            """,
            (budget_id,),
        ).fetchone()
        if row is None:
            return None
        return BudgetUsage(
            held_tokens=row[0], held_cost=row[1], charged_tokens=int(row[2]), charged_cost=row[3]
        )

    def _read_reservation(self, reservation_id: UUID, *, lock: bool) -> Reservation | None:
        query = "SELECT record::text, status, execution_id FROM esku.budget_reservation WHERE id = %s"
        if lock:
            query += " FOR NO KEY UPDATE"
        row = self._connection.execute(query, (reservation_id,)).fetchone()
        if row is None:
            return None
        request = ReservationRequest.model_validate_json(row[0])
        if request.id != reservation_id:
            raise SourceIntegrityError("Stored reservation identity does not match its key")
        return Reservation(request=request, status=ReservationStatus(row[1]), execution_id=row[2])

    def _require_reservation(self, reservation_id: UUID, *, lock: bool = False) -> Reservation:
        reservation = self._read_reservation(reservation_id, lock=lock)
        if reservation is None:
            raise BudgetStateConflict("Reservation does not exist")
        return reservation

    def _close(
        self,
        reservation: Reservation,
        status: ReservationStatus,
        execution_id: UUID | None = None,
        charged_tokens: int = 0,
        charged_cost: Decimal = Decimal(0),
    ) -> None:
        request = reservation.request
        self._connection.execute(
            """
            UPDATE esku.external_budget
            SET held_tokens = held_tokens - %s, held_cost = held_cost - %s,
                charged_tokens = charged_tokens + %s, charged_cost = charged_cost + %s
            WHERE id = %s
            """,
            (
                request.estimated_tokens, request.estimated_cost.amount,
                charged_tokens, charged_cost, request.budget_id,
            ),
        )
        self._connection.execute(
            """
            UPDATE esku.budget_reservation
            SET status = %s, execution_id = %s, closed_at = CURRENT_TIMESTAMP
            WHERE id = %s
            """,
            (status.value, execution_id, request.id),
        )
