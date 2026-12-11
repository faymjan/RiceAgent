import importlib.util
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect
from app.db.migration_state import EXPECTED_ALEMBIC_HEAD


def test_runtime_head_matches_single_fourteen_revision_chain():
    config = Config()
    config.set_main_option('script_location', str(Path(__file__).parents[1] / 'migrations'))
    scripts = ScriptDirectory.from_config(config)
    assert scripts.get_heads() == [EXPECTED_ALEMBIC_HEAD]
    revisions = list(scripts.walk_revisions())
    assert len(revisions) == 14
    assert all(hasattr(r.module, 'REVISION_AUDIT') for r in revisions)


def test_new_governance_migrations_create_indexes_and_reverse_empty_only(tmp_path):
    engine = create_engine('sqlite:///' + str(tmp_path / 'migration.sqlite'))
    modules = []
    with engine.begin() as connection:
        for name in ['0013_algorithm_submissions', '0014_source_authority']:
            filename = Path(__file__).parents[1] / 'migrations' / 'versions' / (name + '.py')
            spec = importlib.util.spec_from_file_location(name, filename)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.op = Operations(MigrationContext.configure(connection))
            module.upgrade()
            modules.append(module)
        schema = inspect(connection)
        assert len(schema.get_unique_constraints('algorithm_submissions')) == 3
        assert len(schema.get_unique_constraints('source_authorities')) == 1
        assert schema.get_indexes('source_authorities')[0]['column_names'] == ['org_id', 'kind', 'resource_id']
        for module in reversed(modules):
            module.downgrade()
        assert inspect(connection).get_table_names() == []
    engine.dispose()
