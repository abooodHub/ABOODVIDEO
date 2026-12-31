"""Pure metadata regressions; runnable with unittest without any application DB."""
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'scripts/check_release_schema_compatibility.py'
spec = importlib.util.spec_from_file_location('schema_gate', path)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class ReleaseSchemaGateTests(unittest.TestCase):
    def evidence(self, revision='0026_review_retention', column=True, sync_columns=True):
        columns = [{'table':'videos','column':'is_test_content','type':'boolean','nullable':'NO'}] if column else []
        columns.extend({'table':'users', 'column': name} for name in ('totp_secret','totp_counter','totp_recovery_hashes'))
        columns.extend({'table':'videos', 'column': name} for name in ('source_sha256','source_fingerprint_kind'))
        columns.append({'table':'visual_review_matches','column':'created_at'})
        if sync_columns:
            columns.extend([
                {'table':'user_subscriptions','column':'source'},
                {'table':'user_subscriptions','column':'external_subject'},
                {'table':'external_identity_links','column':'last_event_sequence'},
            ])
        return {'database': {'transaction_read_only': 'on', 'revisions': [revision],
                             'columns': columns,
                             'tables': ['subscription_plans','user_subscriptions','external_identity_links','storage_nodes','storage_replicas','storage_objects','storage_jobs','storage_traffic','storage_backups','viewer_progress','visual_fingerprint_records','visual_review_matches']}}

    def test_unknown_production_branch_is_blocked(self):
        result = gate.evaluate(self.evidence('9999_unknown_production_branch', False))
        self.assertEqual(result['decision'], 'BLOCKED')
        self.assertEqual(result['migration_path'], [])

    def test_matching_revision_without_required_column_is_blocked(self):
        self.assertEqual(gate.evaluate(self.evidence(column=False))['decision'], 'BLOCKED')

    def test_known_head_with_column_passes_only_schema_gate(self):
        result = gate.evaluate(self.evidence())
        self.assertEqual(result['decision'], 'SCHEMA_GATE_PASS')
        self.assertFalse(result['deployment_authorized'])

    def test_known_ancestor_requires_exact_migration(self):
        result = gate.evaluate(self.evidence('0018_playback_geo_country_policy', False))
        self.assertEqual(result['decision'], 'MIGRATION_REQUIRED')
        self.assertEqual(result['migration_path'], ['0019_explicit_test_content', '0020_subscription_playback_plans', '0021_wordpress_membership_sync', '0022_admin_totp', '0023_storage_replicas', '0024_video_fingerprints', '0025_viewing_insights', '0026_review_retention'])

    def test_head_without_fingerprints_is_blocked(self):
        evidence = self.evidence()
        evidence['database']['columns'] = [c for c in evidence['database']['columns']
                                            if c.get('column') != 'source_sha256']
        self.assertEqual(gate.evaluate(evidence)['decision'], 'BLOCKED')

    def test_rc4_head_without_external_sync_catalog_is_blocked(self):
        self.assertEqual(gate.evaluate(self.evidence(sync_columns=False))['decision'], 'BLOCKED')

    def test_head_without_authenticator_columns_is_blocked(self):
        evidence = self.evidence()
        evidence['database']['columns'] = [c for c in evidence['database']['columns'] if c.get('table') != 'users']
        self.assertEqual(gate.evaluate(evidence)['decision'], 'BLOCKED')

    def test_head_without_storage_tables_is_blocked(self):
        evidence = self.evidence()
        evidence['database']['tables'].remove('storage_nodes')
        self.assertEqual(gate.evaluate(evidence)['decision'], 'BLOCKED')

    def test_missing_read_only_evidence_is_blocked(self):
        evidence = self.evidence(); evidence['database']['transaction_read_only'] = 'off'
        self.assertEqual(gate.evaluate(evidence)['decision'], 'BLOCKED')

    def test_multiple_production_heads_are_blocked(self):
        evidence = self.evidence(); evidence['database']['revisions'].append('another_head')
        self.assertEqual(gate.evaluate(evidence)['decision'], 'BLOCKED')


if __name__ == '__main__':
    unittest.main()
