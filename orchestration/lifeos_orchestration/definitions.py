"""Sprint 4: explicit, observable batch pipeline.

Ingestion -> dbt build (including tests) -> ingestion reconciliation.
The schedule is disabled by default; a user must opt in and configure a file.
"""

import os
import subprocess
from pathlib import Path
from uuid import UUID

import psycopg
from dagster import (
    DefaultScheduleStatus, Definitions, Failure, In, Nothing, OpExecutionContext,
    Out, RetryPolicy, RunRequest, job, op, schedule,
)

from app.ingestion.core import ingest


def import_csv(file_path: str, account_id: str, source_name: str, adapter_name: str) -> dict:
    """Reuse the real Sprint 2.1 importer rather than duplicating ingestion logic."""
    result = ingest(Path(file_path), UUID(account_id), source_name, adapter_name)
    if result['status'] not in ('completed', 'skipped'):
        raise Failure(f"Unexpected ingestion result: {result['status']}")
    return result


def build_analytics() -> None:
    """Run dbt models and tests using writable artifact directories."""

    project_dir = os.getenv(
        "LIFEOS_DBT_DIR", "/workspace/dbt"
    )

    subprocess.run(
        [
            "dbt",
            "build",
            "--project-dir", project_dir,
            "--profiles-dir", project_dir,
            "--log-path", "/tmp/dbt-logs",
            "--target-path", "/tmp/dbt-target",
        ],
        check=True,
        env=os.environ.copy(),
    )


def check_reconciliation(run_id: str) -> None:
    """Reject a pipeline run when its committed records do not reconcile."""
    from app.config import settings
    with psycopg.connect(settings.database_url) as conn:
        row = conn.execute(
            'SELECT is_reconciled FROM analytics.mart_ingestion_reconciliation WHERE run_id = %s',
            (UUID(run_id),),
        ).fetchone()
    if row is None or row[0] is not True:
        raise Failure(f'Ingestion run {run_id} is missing from reconciliation or mismatched')

@op(
    config_schema={
        "file_path": str,
        "account_id": str,
        "source_name": str,
        "adapter_name": str,
    },
    out=Out(dict),
)
def ingest_transactions(context):
    cfg = context.op_config

    result = import_csv(
        cfg["file_path"],
        cfg["account_id"],
        cfg["source_name"],
        cfg["adapter_name"],
    )

    context.log.info(
        f"Ingestion status={result['status']} "
        f"run_id={result['run_id']} "
        f"records_loaded={result['records_loaded']}"
    )

    context.add_output_metadata({
        "run_id": result["run_id"],
        "status": result["status"],
        "records_loaded": result["records_loaded"],
    })

    return result


@op(retry_policy=RetryPolicy(max_retries=1, delay=1))
def transform_finances(context: OpExecutionContext, ingestion: dict) -> dict:
    context.log.info('Building dbt models and running data tests')
    build_analytics()
    return ingestion


@op
def validate_reconciliation(context: OpExecutionContext, ingestion: dict) -> None:
    check_reconciliation(ingestion['run_id'])
    context.log.info('Reconciled ingestion run %s', ingestion['run_id'])


@job(description='CSV ingestion -> dbt build/tests -> per-run reconciliation')
def lifeos_pipeline():
    validate_reconciliation(transform_finances(ingest_transactions()))


@schedule(job=lifeos_pipeline, cron_schedule='0 2 * * *',
          default_status=DefaultScheduleStatus.STOPPED)
def daily_finance_import(_context):
    """Opt-in daily run. Requires a stable file and account; repeat files are skipped."""
    required = ('LIFEOS_SCHEDULE_FILE', 'LIFEOS_SCHEDULE_ACCOUNT_ID', 'LIFEOS_SCHEDULE_SOURCE')
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise Failure('Missing schedule environment variables: ' + ', '.join(missing))
    return RunRequest(run_config={'ops': {'ingest_transactions': {'config': {
        'file_path': os.environ['LIFEOS_SCHEDULE_FILE'],
        'account_id': os.environ['LIFEOS_SCHEDULE_ACCOUNT_ID'],
        'source_name': os.environ['LIFEOS_SCHEDULE_SOURCE'],
        'adapter_name': os.getenv('LIFEOS_SCHEDULE_ADAPTER', 'lifeos'),
    }}}})


defs = Definitions(jobs=[lifeos_pipeline], schedules=[daily_finance_import])
