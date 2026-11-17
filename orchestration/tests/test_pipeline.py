"""Fast unit tests; no PostgreSQL, Docker or dbt required."""
from uuid import uuid4
from unittest.mock import patch

import pytest
from dagster import Failure
from lifeos_orchestration.definitions import lifeos_pipeline, check_reconciliation


def config(account_id=None):
    return {'ops': {'ingest_transactions': {'config': {
        'file_path': '/tmp/test.csv', 'account_id': account_id or str(uuid4()),
        'source_name': 'ci', 'adapter_name': 'lifeos',
    }}}}


def test_pipeline_runs_in_dependency_order():
    events = []
    run_id = str(uuid4())
    def fake_ingest(*args):
        events.append('ingest')
        return {'status': 'completed', 'run_id': run_id, 'records_loaded': 2}
    def fake_build():
        events.append('dbt')
    def fake_reconcile(run):
        assert run == run_id
        events.append('reconcile')
    with patch('lifeos_orchestration.definitions.import_csv', side_effect=fake_ingest), \
         patch('lifeos_orchestration.definitions.build_analytics', side_effect=fake_build), \
         patch('lifeos_orchestration.definitions.check_reconciliation', side_effect=fake_reconcile):
        result = lifeos_pipeline.execute_in_process(run_config=config())
    assert result.success
    assert events == ['ingest', 'dbt', 'reconcile']


def test_skipped_import_still_refreshes_and_reconciles():
    with patch('lifeos_orchestration.definitions.import_csv', return_value={
        'status': 'skipped', 'run_id': str(uuid4()), 'records_loaded': 0,
    }), patch('lifeos_orchestration.definitions.build_analytics') as build, \
         patch('lifeos_orchestration.definitions.check_reconciliation') as check:
        assert lifeos_pipeline.execute_in_process(run_config=config()).success
        build.assert_called_once()
        check.assert_called_once()


def test_invalid_import_prevents_dbt():
    with patch('lifeos_orchestration.definitions.import_csv', side_effect=ValueError('bad CSV')), \
         patch('lifeos_orchestration.definitions.build_analytics') as build:
        result = lifeos_pipeline.execute_in_process(run_config=config(), raise_on_error=False)
        assert not result.success
        build.assert_not_called()


def test_dbt_failure_prevents_reconciliation():
    from subprocess import CalledProcessError
    with patch('lifeos_orchestration.definitions.import_csv', return_value={
        'status': 'completed', 'run_id': str(uuid4()), 'records_loaded': 1,
    }), patch('lifeos_orchestration.definitions.build_analytics', side_effect=CalledProcessError(1, 'dbt')) as build, \
         patch('lifeos_orchestration.definitions.check_reconciliation') as check:
        result = lifeos_pipeline.execute_in_process(run_config=config(), raise_on_error=False)
        assert not result.success
        assert build.call_count == 2  # one retry
        check.assert_not_called()


def test_reconciliation_failure_fails_job():
    with patch('lifeos_orchestration.definitions.import_csv', return_value={
        'status': 'completed', 'run_id': str(uuid4()), 'records_loaded': 1,
    }), patch('lifeos_orchestration.definitions.build_analytics'), \
         patch('lifeos_orchestration.definitions.check_reconciliation', side_effect=Failure('mismatch')):
        result = lifeos_pipeline.execute_in_process(run_config=config(), raise_on_error=False)
        assert not result.success



def test_dbt_build_invokes_models_and_tests():
    from lifeos_orchestration.definitions import build_analytics

    with patch(
        "lifeos_orchestration.definitions.subprocess.run"
    ) as runner:
        with patch.dict(
            "os.environ",
            {"LIFEOS_DBT_DIR": "/workspace/dbt"},
        ):
            build_analytics()

    args, kwargs = runner.call_args

    assert args[0] == [
        "dbt",
        "build",
        "--project-dir",
        "/workspace/dbt",
        "--profiles-dir",
        "/workspace/dbt",
        "--log-path",
        "/tmp/dbt-logs",
        "--target-path",
        "/tmp/dbt-target",
    ]

    assert kwargs["check"] is True

