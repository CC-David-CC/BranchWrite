"""Actual check readiness is visible without certifying a finished task."""
import json, tempfile, unittest
from pathlib import Path
from branchwrite.execution import Executor, Grant
from branchwrite.terminal import ShellConfig
from branchwrite.tool_registry import ToolRegistry
from branchwrite.records import RuntimeLog
from branchwrite.kernel import FrameKernel
from branchwrite.interpreter import Interpreter, Value


class ProjectCheckProgressTests(unittest.TestCase):
    def execute(self, actions, *, progress_feedback=True):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / 'source'
            source.mkdir()
            (source / 'marker').write_text('good')
            executor = Executor.create(source, root / 'world', shell=ShellConfig(timeout=2), project_input=True)
            registry = ToolRegistry(executor, Grant((), False, allow_shell=True, project_files=True))
            program = ['FLOW progress']
            bindings = {}
            for index, action in enumerate(actions):
                label = 'step' + str(index)
                bindings[label] = Value('ToolProposal', json.dumps(action))
                program.extend([
                    'PLAN p-' + label + ' from=' + label + ' against=world -> plan',
                    'ACT a-' + label + ' plan=plan -> outcome',
                    'VERIFY v-' + label + ' contract=project-checks-and-finish input=outcome -> verified',
                    'TRANSFORM f-' + label + ' contract=tool-feedback input=outcome evidence=verified -> view-' + label,
                ])
            program.append('END')
            with RuntimeLog(root / 'ledger') as log:
                spec=dict(schema=1, selected_checks=True)
                if progress_feedback is not None: spec['progress_feedback']=progress_feedback
                runtime = Interpreter(FrameKernel(log), registry, verification=spec)
                runtime.start('\n'.join(program) + '\n', bindings)
                result = runtime.run()
                self.assertEqual(result.status, 'complete')
                self.assertEqual((source / 'marker').read_text(), 'good')
                views = [json.loads(result.value['bindings']['view-step' + str(i)][1]) for i in range(len(actions))]
                return result.value, views

    def check(self, command='test "$(cat marker)" = good'):
        return dict(tool='run_check', arguments=dict(name='content', command=command))

    def test_default_policy_does_not_opt_into_experimental_feedback(self):
        result, views = self.execute([self.check()], progress_feedback=None)
        self.assertFalse(result['verified'])
        self.assertNotIn('check_status', views[0]['verification'])
        self.assertEqual(views[0]['verification']['checks'], [])

    def test_passing_check_is_progress_until_explicit_finish(self):
        unfinished, views = self.execute([self.check()])
        progress = views[0]['verification']
        self.assertFalse(unfinished['verified'])
        self.assertEqual(progress['status'], 'fail')
        self.assertEqual(progress['check_status'], 'pass')
        self.assertTrue(progress['finish_required'])
        self.assertEqual(progress['decision']['next_action'], 'request_finish')
        self.assertEqual(progress['checks'], [dict(name='content', status='pass', exit_code=0, disposition='exited')])
        self.assertNotIn('command', progress['checks'][0])
        finished, views = self.execute([self.check(), dict(tool='finish', arguments=dict(answer='checked marker contents'))])
        self.assertTrue(finished['verified'])
        self.assertEqual(views[-1]['verification']['status'], 'pass')
        self.assertEqual(views[-1]['verification']['decision']['next_action'], 'accept_verified_result')

    def test_successful_exploration_does_not_become_a_named_check(self):
        result, views = self.execute([dict(tool='run_shell', arguments=dict(command='test -f marker'))])
        self.assertFalse(result['verified'])
        self.assertEqual(views[0]['verification']['check_status'], 'fail')
        self.assertEqual(views[0]['verification']['checks'], [])

    def test_failed_and_stale_receipts_are_not_ready_to_finish(self):
        _, views = self.execute([self.check('exit 7')])
        self.assertEqual(views[0]['verification']['check_status'], 'fail')
        _, views = self.execute([
            self.check(),
            dict(tool='read_file', arguments=dict(path='marker')),
            dict(tool='replace', arguments=dict(path='marker', before='good', after='changed')),
        ])
        self.assertEqual(views[0]['verification']['check_status'], 'pass')
        self.assertEqual(views[-1]['verification']['check_status'], 'fail')
        self.assertEqual(views[-1]['verification']['checks'][0]['status'], 'fail')
        decision = views[-1]['verification']['decision']
        self.assertEqual((decision['next_action'], decision['regressed']), ('recheck_regression', 1))

    def test_changed_check_command_is_new_evidence(self):
        _, views = self.execute([self.check('exit 7'), self.check('test -f marker')])
        decision = views[-1]['verification']['decision']
        self.assertEqual((decision['gained'], decision['added'], decision['removed']), (0, 1, 1))

    def test_progress_holds_compute_but_consumes_a_retry(self):
        from branchwrite.thinking_ladder import checked_retry_rung, planning_context

        def verdict(*statuses):
            return dict(policy='project-checks-and-finish', policy_identity='same',
                        status='fail', checks=[dict(name=str(i), command='test', status=status)
                                              for i, status in enumerate(statuses)])

        before = verdict('fail', 'fail', 'pass')
        progress = verdict('pass', 'fail', 'pass')
        self.assertEqual(checked_retry_rung('standard', 1, [before, progress]), 1)
        self.assertEqual(checked_retry_rung('standard', 1, [before, verdict('pass','fail','fail')]), 2)
        self.assertEqual(checked_retry_rung('standard', 1, [before, dict(progress, policy_identity='other')]), 2)
        self.assertIsNone(checked_retry_rung('standard', 1, [before, progress] * 2))
        plan = dict(schema=2, mode='standard', profile='control', origin_model_frame='origin',
                    rung=1, handled_failures=('first','second'))
        self.assertEqual(planning_context(plan), plan)

    def test_retry_stops_only_for_same_host_failure_receipts(self):
        from branchwrite.thinking_ladder import repeated_finish_evidence
        row = dict(name='test', command='unit', command_frame='act-1', status='fail')
        verdict = dict(policy='project-checks-and-finish', policy_identity='project-a',
                       status='fail', task_verdict='verified_failure', checks=(row,))
        self.assertTrue(repeated_finish_evidence(verdict, dict(verdict, outcome_operation_id='finish-2')))
        for changes in [dict(checks=(dict(row, command_frame='act-2'),)), dict(checks=()),
                        dict(policy_identity='project-b'), dict(task_verdict='tool_progress')]:
            self.assertFalse(repeated_finish_evidence(verdict, dict(verdict, **changes)))


if __name__ == '__main__':
    unittest.main()
