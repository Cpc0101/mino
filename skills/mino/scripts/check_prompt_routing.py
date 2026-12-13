"""Current-request routing smoke using synthetic hook sessions in a temporary install."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from install_codex_guard import RUNTIME_FILES


def main():
    source = Path(__file__).resolve().parents[1] / 'hooks'
    with tempfile.TemporaryDirectory(prefix='mino-prompt-routing-') as folder:
        root = Path(folder)
        for name in (*RUNTIME_FILES, 'mino_user_prompt_submit.py', 'mino_post_tool_use.py', 'mino_stop_continue.py'):
            shutil.copy2(source / name, root / name)
        marker_root = root / 'mino-test-sessions'
        ledger_root = root / 'mino-test-runs'
        marker_root.mkdir(); ledger_root.mkdir()
        for index, prompt in enumerate(('停止测试，检查产品代码并部署服务', '继续原测试任务',
                                        '这个 guide 是一次加载全部技能吗？', '人工用例已写完，不是脚本，继续编写',
                                        '这次用飞书新源，不是上次的CSV')):
            session = f'synthetic-{index}'
            key = hashlib.sha256(session.encode()).hexdigest() + '.json'
            (marker_root / key).write_text(json.dumps({'session_id': session, 'expires_at': time.time() + 3600,
                'profile': 'execute-only', 'workflow_id': 'synthetic-workflow'}))
            (ledger_root / key).write_text(json.dumps({'session_id': session, 'workflow_id': 'synthetic-workflow',
                'required': True, 'terminal': False}))
            result = subprocess.run([sys.executable, str(root / 'mino_user_prompt_submit.py')],
                input=json.dumps({'session_id': session, 'prompt': prompt}), text=True, capture_output=True, check=True)
            assert not (marker_root / key).exists()
            ledger = json.loads((ledger_root / key).read_text())
            assert ledger['awaiting_classification'] is True
            context = json.loads(result.stdout)['hookSpecificOutput']['additionalContext']
            assert 'Classify the CURRENT' in context or '先按用户本条请求' in context
            assert '不是取消信号' not in context
            assert 'agent_task_reconfigure' in context
            assert 'CURRENT source identity' in context or 'keep locked source/recovery IDs' in context
            stop = subprocess.run([sys.executable, str(root / 'mino_stop_continue.py')],
                input=json.dumps({'session_id': session}), text=True, capture_output=True, check=True)
            assert not stop.stdout.strip()

    tests = source.parent / 'tests'
    for pattern in ('test_progressive_context.py', 'test_skill_docs.py'):
        subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', str(tests), '-p', pattern], check=True)
    print('PASS: current-source routing, detached guards, audited same-task profile sync and recovery regressions (temporary installs only)')


if __name__ == '__main__':
    main()
