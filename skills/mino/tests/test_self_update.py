from __future__ import annotations
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_updates as checks
import self_update as updater
import update_policy as policy


class SelfUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.roots = [self.base / 'codex/skills', self.base / 'cursor/skills']
        for root in self.roots:
            (root / 'mino').mkdir(parents=True)
            (root / 'mino/SKILL.md').write_text('old')
            (root / 'VERSION').write_text('0.1.56')
            (root / 'third-party').mkdir()
            (root / 'third-party/SKILL.md').write_text('keep')
        self.source = self.base / 'source'
        (self.source / 'skills/mino').mkdir(parents=True)
        (self.source / 'skills/mino/SKILL.md').write_text('updated')
        (self.source / 'VERSION').write_text('0.1.57')
        self.receipt = self.base / 'last-self-update.json'
        self.snapshot = {'skills': [{'root': str(r), 'current': '0.1.56', 'latest': '0.1.57', 'state': 'update_available'} for r in self.roots],
                         'scout': {'state': 'current'}, 'routing_policy': {'state': 'current', 'path': str(self.base/'AGENTS.md')},
                         'codex_guard': {'state': 'current', 'path': str(self.base/'hooks.json')},
                         'check_complete': True, 'update_available': True}
        self.snapshot['consent_actions'] = checks._build_consent_actions(self.snapshot['skills'], self.snapshot['scout'], self.snapshot['routing_policy'], self.snapshot['codex_guard'])
        self.approved = policy.enable_policy(self.snapshot, {'skills','scout','hooks','routing'}, self.base/'policy.json')
        self.final = {**self.snapshot, 'skills': [{'root': str(r), 'current': '0.1.57', 'state': 'current'} for r in self.roots], 'consent_actions': [], 'update_available': False}

    def scout_action(self):
        with patch.object(checks.shutil, 'which', return_value='/fixture/mino-scout'):
            return checks._build_consent_actions([], {'state':'update_available','current':'0.1.191','latest':'0.1.192',
                'build_id':'0.1.192-fixed','release_tag':'v0.1.192','method':'mino-scout update-check'},
                {'state':'current'},{'state':'current'})[0]

    def scout_snapshot(self):
        action=self.scout_action()
        return {**self.final, 'scout':{'state':'update_available'}, 'update_available':True, 'consent_actions':[action]}

    def test_default_policy_is_read_only(self):
        with patch.object(updater.install_skills, '_clone_repository') as clone:
            result=updater.run_maintenance(self.snapshot, {'enabled':False}, self.receipt)
        clone.assert_not_called()
        self.assertTrue(result['checks']['consent_required'])
        self.assertEqual(result['state'],'pending')
        self.assertEqual((self.roots[0]/'VERSION').read_text(),'0.1.56')

    def test_one_checkout_updates_all_roots_and_preserves_third_party(self):
        with patch.object(updater.install_skills, '_clone_repository', return_value=self.source) as clone, \
             patch.object(updater, 'command_json', return_value=self.final):
            result=updater.run_maintenance(self.snapshot,self.approved,self.receipt)
        self.assertEqual(clone.call_count,1)
        self.assertEqual(result['state'],'current')
        self.assertTrue(result['requires_new_session'])
        for root in self.roots:
            self.assertEqual((root/'VERSION').read_text(),'0.1.57')
            self.assertEqual((root/'third-party/SKILL.md').read_text(),'keep')
            self.assertFalse((root/'mino').is_symlink())

    def test_unapproved_root_and_first_install_remain_pending(self):
        extra={'id':'skill:/new/skills','kind':'update_skill','root':'/new/skills'}
        missing={'id':'scout','kind':'install_scout','command':None}
        data=policy.authorize({**self.snapshot,'consent_actions':[*self.snapshot['consent_actions'],extra,missing]},self.approved)
        self.assertEqual(len(data['automatic_actions']),2)
        self.assertEqual(data['consent_actions'],[{**a, 'requires_user_confirmation': True} for a in [extra,missing]])
        self.assertTrue(all(not a['requires_user_confirmation'] for a in data['automatic_actions']))

    def test_only_existing_outdated_hooks_are_approved(self):
        for state in ('missing','conflict','error','outdated'):
            guard={'state':state,'path':str(self.base/'hooks.json')}
            actions=checks._build_consent_actions([],{'state':'current'},{'state':'current'},guard)
            result=policy.authorize({**self.snapshot,'codex_guard':guard,'consent_actions':actions},self.approved)
            self.assertEqual(bool(result['automatic_actions']),state=='outdated')

    def test_authorization_is_idempotent_and_revocation_rechecks_actions(self):
        first = policy.authorize(self.snapshot, self.approved)
        self.assertEqual(policy.authorize(first, self.approved), first)
        revoked = policy.authorize(first, {'enabled': False})
        self.assertFalse(revoked['automatic_actions'])
        self.assertTrue(revoked['consent_required'])
        self.assertTrue(all(a['requires_user_confirmation'] and 'authorization' not in a
                            for a in revoked['consent_actions']))

    def test_fresh_cli_preflight_preserves_and_executes_authorized_hooks(self):
        guard = {**self.final['codex_guard'], 'state': 'outdated'}
        routing = {**self.final['routing_policy'], 'state': 'outdated'}
        fresh = {**self.final, 'codex_guard': guard, 'routing_policy': routing,
                 'consent_actions': checks._build_consent_actions([], {'state': 'current'}, routing, guard)}
        fresh = policy.authorize(fresh, self.approved)
        calls = []
        def command(args, timeout=180):
            calls.append(args)
            if 'check_updates.py' in args[1]:
                return fresh if len(calls) == 1 else policy.authorize(self.final, self.approved)
            return {'state': 'current', 'requires_new_session': True}
        with patch.object(updater.install_skills, '_clone_repository', return_value=self.source), \
             patch.object(updater, 'command_json', side_effect=command):
            result = updater.run_maintenance(self.snapshot, self.approved, self.receipt)
        self.assertEqual([Path(c[1]).name for c in calls], [
            'check_updates.py', 'install_routing_policy.py', 'install_codex_guard.py', 'check_updates.py'])
        self.assertEqual(result['state'], 'current')
        self.assertEqual([a['id'] for a in result['actions'][-2:]], ['routing_policy', 'codex_guard'])

    def test_final_checks_keep_unexecuted_authorized_actions_visible(self):
        original = updater.scout_handoff(self.scout_action(), {'scout_id': 'abc123'})
        policy.atomic_write(self.receipt, {'scout_operation': original})
        snapshot = policy.authorize(self.scout_snapshot(), self.approved)
        with patch.object(updater, 'command_json') as command:
            result = updater.run_maintenance(snapshot, self.approved, self.receipt)
        command.assert_not_called()
        self.assertEqual(len(result['checks']['automatic_actions']), 1)
        self.assertEqual(result['next_tool']['name'], 'scout_update_status')

    def test_confirmed_expired_recovery_ignores_new_authorized_release(self):
        original = updater.scout_handoff(self.scout_action(), {'scout_id': 'abc123'})
        observed = {'node_id': 'abc123', 'operation_id': original['operation_id'],
                    'state': 'expired', 'params': {**{k: original[k] for k in ('build_id', 'release_tag', 'wait_seconds', 'reason')},
                                                  'action': 'update', 'rollback_of': ''},
                    'deadline': 1000, 'dispatched_at': None, 'update_hold': False,
                    'result': {'reason': 'idle timeout; not dispatched'}}
        policy.atomic_write(self.receipt, {'scout_operation': original})
        updater.record_scout(self.receipt, observed)
        snapshot = self.scout_snapshot()
        action = snapshot['consent_actions'][0]
        action.update(operation_id='new-operation', build_id='0.1.193-fixed', release_tag='v0.1.193')
        schema = {'inputSchema': {'properties': {'resume_expired_deadline': {'type': 'number'}}}}
        with patch.object(updater, 'command_json') as command:
            result = updater.run_maintenance(snapshot, self.approved, self.receipt, scout_update_schema=schema)
        command.assert_not_called()
        self.assertEqual(result['next_tool'], {'name': 'scout_update', 'arguments': {
            **observed['params'], 'node_id': original['node_id'],
            'operation_id': original['operation_id'], 'resume_expired_deadline': 1000}})
        self.assertEqual(result['scout_operation']['operation_id'], original['operation_id'])
        self.assertEqual(result['scout_operation']['confirmed_receipt'], observed)
        self.assertNotIn('scout_operation_history', result)
        again = updater.run_maintenance(snapshot, self.approved, self.receipt, scout_update_schema=schema)
        self.assertNotIn('next_tool', again)
        self.assertIn('Single bounded recovery', again['blocked_reason'])

    def test_expired_incomplete_receipts_block_without_replacement_or_polling(self):
        for scenario in ('unconfirmed', 'wrong_node', 'wrong_operation', 'wrong_build',
                         'wrong_release', 'bad_receipt', 'bad_params', 'same_build',
                         'same_operation', 'waiting', 'unauthorized'):
            with self.subTest(scenario=scenario):
                original = updater.scout_handoff(self.scout_action(), {'scout_id': 'abc123'})
                original['state'] = 'expired'
                observed = {'node_id': original['node_id'], 'operation_id': original['operation_id'],
                            'state': 'expired', 'params': {k: original[k] for k in ('build_id', 'release_tag')}}
                original['confirmed_receipt'] = observed
                snapshot = self.scout_snapshot()
                action = snapshot['consent_actions'][0]
                action.update(operation_id='new-operation', build_id='0.1.193-fixed', release_tag='v0.1.193')
                if scenario == 'unconfirmed':
                    original.pop('confirmed_receipt')
                elif scenario.startswith('wrong_'):
                    key = {'wrong_node': 'node_id', 'wrong_operation': 'operation_id',
                           'wrong_build': 'build_id', 'wrong_release': 'release_tag'}[scenario]
                    (observed['params'] if key in ('build_id', 'release_tag') else observed)[key] = 'wrong'
                elif scenario == 'bad_receipt':
                    original['confirmed_receipt'] = 'expired'
                elif scenario == 'bad_params':
                    observed['params'] = 'invalid'
                elif scenario == 'same_build':
                    action['build_id'] = original['build_id']
                elif scenario == 'same_operation':
                    action['operation_id'] = original['operation_id']
                elif scenario == 'waiting':
                    original['state'] = observed['state'] = 'waiting_idle'
                policy.atomic_write(self.receipt, {'scout_operation': original})
                approved = {'enabled': False} if scenario == 'unauthorized' else self.approved
                with patch.object(updater, 'command_json') as command:
                    result = updater.run_maintenance(snapshot, approved, self.receipt)
                command.assert_not_called()
                if scenario == 'waiting':
                    self.assertEqual(result['next_tool'], {'name': 'scout_update_status', 'arguments': {
                        'node_id': original['node_id'], 'operation_id': original['operation_id']}})
                    self.assertEqual(result['state'], 'pending')
                else:
                    self.assertNotIn('next_tool', result)
                    self.assertEqual(result['state'], 'failed')
                    self.assertTrue(result['blocked_reason'])
                self.assertEqual(result['scout_operation'], original)
                self.assertNotIn('scout_operation_history', result)

    def test_scout_history_survives_subsequent_maintenance(self):
        original = updater.scout_handoff(self.scout_action(), {'scout_id': 'abc123'})
        history = [{'operation_id': 'expired-original', 'state': 'expired'}]
        policy.atomic_write(self.receipt, {'scout_operation': original, 'scout_operation_history': history})
        with patch.object(updater, 'command_json') as command:
            result = updater.run_maintenance(self.scout_snapshot(), self.approved, self.receipt)
        command.assert_not_called()
        self.assertEqual(result['scout_operation_history'], history)

    def test_invalid_policy_fails_closed(self):
        path=self.base/'invalid.json';path.write_text('{"enabled":true}')
        self.assertFalse(policy.read_policy(path)['enabled'])
        self.assertEqual(policy.read_policy(path)['source'],'invalid')
        self.assertEqual(policy.read_policy(self.base/'missing')['source'],'default')

    def test_version_race_does_not_modify_any_root(self):
        (self.source/'VERSION').write_text('0.1.58')
        with patch.object(updater.install_skills,'_clone_repository',return_value=self.source), \
             patch.object(updater,'command_json',return_value=self.snapshot):
            result=updater.run_maintenance(self.snapshot,self.approved,self.receipt)
        self.assertEqual(result['state'],'failed')
        self.assertTrue(all((r/'VERSION').read_text()=='0.1.56' for r in self.roots))

    def test_running_scout_returns_fixed_mcp_handoff_without_stop(self):
        calls=[]
        def command(args,timeout=180):
            calls.append(args)
            return {'running':True,'scout_id':'abc123'}
        with patch.object(updater,'command_json',side_effect=command):
            result=updater.run_maintenance(self.scout_snapshot(),self.approved,self.receipt)
        self.assertEqual(calls,[['/fixture/mino-scout','status']])
        self.assertEqual(result['next_tool']['name'],'scout_update')
        self.assertEqual(result['next_tool']['arguments']['build_id'],'0.1.192-fixed')
        self.assertEqual(result['state'],'pending')
        self.assertNotIn('stop',str(calls))

    def test_pending_mcp_operation_survives_a_new_release(self):
        original=updater.scout_handoff(self.scout_action(),{'scout_id':'abc123'})
        policy.atomic_write(self.receipt,{'scout_operation':original})
        data=self.scout_snapshot();data['consent_actions'][0]['build_id']='newer-build'
        with patch.object(updater,'command_json') as command:
            result=updater.run_maintenance(data,self.approved,self.receipt)
        command.assert_not_called()
        self.assertEqual(result['next_tool']['name'],'scout_update_status')
        self.assertEqual(result['next_tool']['arguments']['operation_id'],original['operation_id'])
        self.assertEqual(result['scout_operation']['build_id'],original['build_id'])

    def test_offline_timeout_preserves_original_operation_without_replay(self):
        action=self.scout_action();calls=[]
        def command(args,timeout=180):
            calls.append(args)
            if args[1]=='status':return {'running':False,'scout_id':'abc123'}
            if args[1]=='update-status':return {'state':'not_found','operation_id':action['operation_id']}
            raise subprocess.TimeoutExpired(args,timeout)
        with patch.object(updater,'command_json',side_effect=command):
            first=updater.run_maintenance(self.scout_snapshot(),self.approved,self.receipt,0)
            second=updater.run_maintenance(self.scout_snapshot(),self.approved,self.receipt,0)
        self.assertEqual(sum(c[1]=='update' for c in calls),1)
        self.assertEqual(first['state'],'failed')
        self.assertEqual(second['state'],'failed')
        self.assertEqual(second['scout_operation']['operation_id'],action['operation_id'])

    def test_accepted_local_update_is_not_success(self):
        action=self.scout_action()
        with patch.object(updater,'command_json',return_value={'state':'installing','operation_id':action['operation_id']}):
            result=updater.poll_local(action,0)
        self.assertEqual(result['state'],'installing')
        self.assertEqual(result['next_command'][1],'update-status')

    def test_needs_operator_is_not_polled_or_replaced(self):
        original = updater.scout_handoff(self.scout_action(), {'scout_id': 'abc123'})
        policy.atomic_write(self.receipt, {'scout_operation': original})
        observed = {'node_id': original['node_id'], 'operation_id': original['operation_id'],
                    'params': {k: original[k] for k in ('build_id', 'release_tag')}, 'state': 'needs_operator'}
        updater.record_scout(self.receipt, observed)
        with patch.object(updater, 'command_json', side_effect=AssertionError):
            result = updater.run_maintenance(self.scout_snapshot(), self.approved, self.receipt)
        self.assertEqual(result['state'], 'failed')
        self.assertNotIn('next_tool', result)

    def test_manual_local_reconciliation_requires_original_running_build(self):
        action = self.scout_action()
        original = {**action, 'state': 'needs_operator', 'transport': 'cli'}
        policy.atomic_write(self.receipt, {'scout_operation': original})
        observed = {'state': 'succeeded', 'operation_id': original['operation_id'],
                    'running_version_verified': True, 'running_build_id': original['build_id']}
        with patch.object(checks.shutil, 'which', return_value='/fixture/mino-scout'), patch.object(
                updater, 'command_json', return_value=observed) as command:
            receipt = updater.reconcile_local(self.receipt)
            self.assertEqual(receipt['state'], 'needs_verification')
            command.assert_called_once_with(['/fixture/mino-scout', 'update-status', original['operation_id']], 15)

    def test_cli_status_wait_does_not_hold_maintenance_lock(self):
        action = self.scout_action()
        def command(args, timeout=180):
            if args[1] == 'status':
                return {'running': False, 'scout_id': 'abc123'}
            if args[1] == 'update-status':
                return {'state': 'installing', 'operation_id': action['operation_id']}
            self.fail('unexpected command: ' + str(args))
        with patch.object(updater, 'command_json', side_effect=command):
            result = updater.run_maintenance(self.scout_snapshot(), self.approved, self.receipt, 0)
        def observe(action, wait_seconds):
            with updater.maintenance_lock(self.receipt.with_name('self-update.lock')):
                return {'state': 'rolled_back', 'operation_id': action['operation_id']}
        with patch.object(updater, 'poll_local', side_effect=observe), patch.object(checks.shutil, 'which', return_value='/fixture/mino-scout'):
            result = updater.finish_local_wait(self.receipt, result, self.approved, 30)
        self.assertEqual(result['state'], 'failed')
        self.assertNotIn('next_command', result['scout_operation'])

    def test_unverified_running_build_is_rejected(self):
        action=self.scout_action()
        with patch.object(updater,'command_json',return_value={'state':'succeeded','operation_id':action['operation_id'],'running_build_id':action['build_id']}):
            with self.assertRaises(ValueError):updater.poll_local(action,0)

    def test_mcp_receipts_require_identity_and_actual_running_verification(self):
        original=updater.scout_handoff(self.scout_action(),{'scout_id':'abc123'})
        policy.atomic_write(self.receipt,{'scout_operation':original})
        observed={'operation_id':original['operation_id'],'node_id':'abc123','params':{'build_id':original['build_id'],'release_tag':original['release_tag']},'state':'waiting_idle','result':{},'running_version_verified':False}
        self.assertEqual(updater.record_scout(self.receipt,observed)['state'],'waiting_idle')
        with self.assertRaises(ValueError):updater.record_scout(self.receipt,{**observed,'node_id':'wrong'})
        with self.assertRaises(ValueError):updater.record_scout(self.receipt,{**observed,'state':'succeeded'})
        observed.update(state='succeeded',running_version_verified=True,result={'running_build_id':original['build_id'],'running_version_verified':True})
        self.assertEqual(updater.record_scout(self.receipt,observed)['state'],'succeeded')

    def test_maintenance_lock_prevents_concurrent_installers(self):
        with updater.maintenance_lock(self.base/'update.lock'):
            with self.assertRaises(OSError):
                with updater.maintenance_lock(self.base/'update.lock'):pass

    def test_direct_maintenance_call_obeys_receipt_lock(self):
        with updater.maintenance_lock(self.receipt.with_name('self-update.lock')):
            with self.assertRaises(OSError):
                updater.run_maintenance(self.snapshot, self.approved, self.receipt)

    def test_installed_version_advancing_after_preflight_is_not_downgraded(self):
        for root in self.roots:(root/'VERSION').write_text('0.1.60')
        with patch.object(updater.install_skills,'_clone_repository',return_value=self.source), patch.object(updater.install_skills,'install_from_source') as install:
            result=updater.run_maintenance(self.snapshot,self.approved,self.receipt)
        install.assert_not_called()
        self.assertEqual([a['state'] for a in result['actions']],['skipped_current','skipped_current'])
        self.assertTrue(all((r/'VERSION').read_text()=='0.1.60' for r in self.roots))

    def test_status_receipt_unwraps_original_operation_and_removes_submit(self):
        original=updater.scout_handoff(self.scout_action(),{'scout_id':'abc123'})
        policy.atomic_write(self.receipt,{'scout_operation':original,'next_tool':original['next_tool']})
        observed={'node_id':'abc123','operation_id':original['operation_id'],'params':{'build_id':original['build_id'],'release_tag':original['release_tag']},'state':'waiting_idle'}
        updater.record_scout(self.receipt,{'node_id':'abc123','operation':observed})
        self.assertEqual(policy.read_document(self.receipt)['next_tool']['name'],'scout_update_status')
        with self.assertRaises(ValueError):updater.record_scout(self.receipt,{'operation':None})

    def test_cli_stderr_json_preserves_concrete_failure(self):
        process=subprocess.CompletedProcess(['scout'],1,'','{"error":"node_busy"}')
        with patch.object(updater.subprocess,'run',return_value=process):
            with self.assertRaisesRegex(RuntimeError,'node_busy'):updater.command_json(['scout'])

    def test_release_checks_are_parallel_not_serial(self):
        barrier=threading.Barrier(2)
        def skill(timeout):barrier.wait(2);return ('0.1.57','fixture','')
        def scout(timeout):barrier.wait(2);return ({'state':'current'},[])
        with patch.object(checks,'_latest_skill',side_effect=skill),patch.object(checks,'_check_scout',side_effect=scout),patch.object(checks,'_assemble_checks',return_value={'done':True}):
            self.assertEqual(checks.run_checks(1),{'done':True})


if __name__=='__main__':unittest.main()
