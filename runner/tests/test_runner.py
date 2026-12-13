from contextlib import redirect_stderr, redirect_stdout
import io
import email.parser
import email.policy
import hashlib
from http.client import RemoteDisconnected
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import unittest
from unittest.mock import patch

import mino_runner
from mino_runner.appium_session import appium_session, free_port, mobile_device_env, normalize_device_sn
from mino_runner.cli import main, parse_args
from mino_runner.cache import Cancelled, checkout, link_dependencies, RunControl, stop_group
from mino_runner.executor import REPORTER
from mino_runner.uploader import collect

CLI = [sys.executable, "-m", "mino_runner"]
FAKE = """
import json, os, sys
from pathlib import Path
env = os.environ
root = Path(__file__).parent
mode = (root/'mode').read_text()
assert env['CI'] == '1' and 'TOP_SECRET_HOST_KEY' not in env
assert sys.argv[1] == 'test'
assert sys.argv[-5:-1] == ['--workers=1','--retries=0','--trace=retain-on-failure','--forbid-only']
assert sys.argv[-1].startswith('--reporter=') and Path(sys.argv[-1].split('=',1)[1]).exists()
assert env['MINO_RUN_ID'] == 'run7' and env['BASE_URL'] == 'https://example.invalid'
assert env['DEVICE_SN'] == 'first' and env['APP_BUNDLE_ID'] == 'demo'
if env['MINO_PLATFORM'] != 'web':
    assert env['APPIUM_SESSION_URL'].endswith('/session/abc')
(root/'work').write_text(str(Path.cwd()))
(root/'link').write_text(os.readlink('node_modules'))
out = Path(env['MINO_RECEIPT_PATH'])
if mode == 'missing': sys.exit()
if mode == 'broken': out.write_text('{'); sys.exit()
tests = []
duration = {'float': 7.6, 'bool': True, 'negative': -0.5, 'string': '7.6',
            'null': None, 'nan': float('nan'), 'inf': float('inf')}.get(mode, 7)
for file in sys.argv[2:-5]:
    assert Path(file).read_text() == 'old'
    if mode == 'empty' or mode == 'partial' and tests: continue
    status = mode if mode in ('failed','skipped') else 'passed'
    failed = status == 'failed'
    attachments = []
    for name,mime in [('shot','image/png'),('trace','application/zip')]:
        Path(name).write_bytes(b'abc'+name.encode())
        attachments.append(dict(name=name,mime=mime,path=name))
    tests.append(dict(file=file, status=status, duration_ms=duration,
        assertions=[dict(title='expect(foo)',passed=not failed,line=2,error='bad' if failed else None)],
        errors=['bad'] if failed else [], attachments=attachments))
if mode == 'invalid': del tests[0]['duration_ms']
out.write_text(json.dumps(dict(tests=tests)))
sys.exit(int(mode == 'failed'))
"""

TREE = """
import os, sys, subprocess, signal, time
from pathlib import Path
root = Path(__file__).parent
if 'grand' in sys.argv:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    (root/'grand').write_text(str(os.getpid()))
else:
    child = subprocess.Popen([sys.executable, __file__, 'grand'])
    (root/'child').write_text(str(os.getpid()))
time.sleep(60)
"""

SERVER = """
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
root = Path(os.environ['ROOT'])
class Handler(BaseHTTPRequestHandler):
    def handle_request(self):
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or '{}')
        with (root/'events').open('a') as f:
            print(json.dumps([self.command, self.path, body, os.getpid(), os.getpgrp()]), file=f)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"value":{"ready":true,"sessionId":"abc"}}')
    do_GET = do_POST = do_DELETE = handle_request
assert sys.argv[1] == '--port'
HTTPServer(('127.0.0.1', int(sys.argv[2])), Handler).serve_forever()
"""


def executable(path, body):
    path.write_text("#!" + sys.executable + "\n" + body)
    path.chmod(0o755)


def stopped(pid):
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        stat = Path(f'/proc/{pid}/stat')
        if stat.exists() and ') Z ' in stat.read_text():
            return True
        time.sleep(0.03)
    return False


class TestRunner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = dict(os.environ, ROOT=str(self.root), TMPDIR=str(self.root),
                        PATH=str(self.root) + os.pathsep + os.environ['PATH'],
                        FABRIC_DEVICE_SN='first', IOS_UDID='second', ADB_SERIAL='third',
                        MINO_UPLOAD_URL='', MINO_UPLOAD_TOKEN='', APPIUM_URL='',
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        self.repo = self.root / "repo"
        self.project = self.repo / "native"
        nested = self.project / "tests/group"
        nested.mkdir(parents=True)
        for path in [self.project/'A.spec.ts', nested/'B.spec.ts',
                     self.project/'C.spec.ts', nested/'C.spec.ts']:
            path.write_text("old")
        for name in ("package.json", "package-lock.json"):
            (self.project/name).write_text("{}")
        self.git("init", "-q")
        self.sha = self.commit()
        (self.project/'A.spec.ts').write_text('new')
        self.commit()
        self.cache = self.root / "cache"
        self.out = self.root / "results/out.json"
        self.fake = self.root / "fake"
        executable(self.fake, FAKE)
        executable(self.root/"npm", """
import sys, os
from pathlib import Path
assert sys.argv[1:] == ['ci','--ignore-scripts','--no-audit','--no-fund']
assert Path('package.json').exists() and Path('package-lock.json').exists()
with (Path(os.environ['ROOT'])/'calls').open('a') as f: print('ci', file=f)
Path('node_modules').mkdir()
if os.getenv('MODE') == 'npmfail': sys.exit(1)
""")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo,
                                       env=self.env, stderr=subprocess.PIPE, text=True).strip()

    def commit(self):
        self.git("add", ".")
        self.git("-c", "user.name=test", "-c", "user.email=a@example.invalid",
                 "commit", "-qm", "test")
        return self.git("rev-parse", "HEAD")

    def command(self, *args):
        return CLI + ["run", "--run-id", "run7", "--platform", "web", "--repo", self.repo,
                      "--sha", self.sha, "--cases", " A , B ", "--cache-dir", self.cache,
                      "--playwright-cmd", shlex.quote(str(self.fake)), "--bundle-id", "demo",
                      "--base-url", "https://example.invalid", "--result-out", self.out, *args]

    def verify(self, stdout, code):
        result = json.loads(self.out.read_text())
        self.assertEqual(stdout.strip(), "MINO_RUNNER_RESULT_JSON:" +
                         json.dumps(result, separators=(",", ":")))
        self.assertEqual(result['summary'], dict(total=len(result['cases']), **{
            s: sum(c['status'] == s for c in result['cases'])
            for s in ('error','passed','skipped','failed')}))
        self.assertEqual(code, int(result['framework_status'] != 'completed' or
                                   result['summary']['passed'] != result['summary']['total']))
        self.assertFalse(list(self.root.glob('mino-work-*')))
        return result

    def invoke(self, *args, mode='passed'):
        (self.root/'mode').write_text(mode)
        p = subprocess.run(self.command(*args), text=True, capture_output=True,
                           timeout=15, env=dict(self.env, MODE=mode))
        self.assertEqual(p.stderr, '')
        return self.verify(p.stdout, p.returncode)

    def test_check(self):
        for name in ('node', 'npm', 'git', 'adb', 'xcrun', 'npx'):
            executable(self.root/name, "print('v1.2.3')")
        (self.root/'chromium-99').mkdir()
        env = dict(self.env, PATH=str(self.root), PLAYWRIGHT_BROWSERS_PATH=str(self.root))
        report = json.loads(subprocess.check_output(CLI+['check','--json'], env=env))
        self.assertTrue(report['ready'])
        self.assertTrue(report['platforms']['web'])
        self.assertEqual(report['playwright']['caches'][0]['browsers'], ['chromium-99'])
        self.assertFalse(report['tools']['appium']['available'])
        self.assertEqual(report['tools']['node']['version'], 'v1.2.3')
        self.assertEqual(len(report['tools']), 7)

    def test_invalid_args(self):
        for option, value in [('--sha','g'*40),('--sha','abc'),('--cases',' ,  ')]:
            p = subprocess.run(self.command(option, value), capture_output=True, env=self.env)
            self.assertEqual(p.returncode, 2)
            self.assertIn(option.encode(), p.stderr)

    def test_cache_and_artifacts(self):
        digest = hashlib.sha256(b'{}').hexdigest()
        for _ in range(2):
            result = self.invoke()
            self.assertEqual(result['lock_sha256'], digest)
            self.assertEqual(result['summary']['passed'], 2, result)
            self.assertFalse(Path((self.root/'work').read_text()).exists())
            self.assertEqual(Path((self.root/'link').read_text()), self.cache/'deps'/digest/'node_modules')
            for case in result['cases']:
                self.assertTrue(case['assertions'][0]['passed'])
                self.assertEqual(case['duration_ms'], 7)
                self.assertEqual(case['upload_errors'], [])
                self.assertEqual(len(case['artifacts']), 2)
                for a in case['artifacts']:
                    content = Path(a['path']).read_bytes()
                    self.assertEqual(a['sha256'], hashlib.sha256(content).hexdigest())
                    self.assertEqual(a['size'], len(content))
        self.assertEqual((self.root/'calls').read_text(), 'ci\n')
        mirror = self.cache/'repos'/(hashlib.sha256(str(self.repo).encode()).hexdigest()+'.git')
        self.assertEqual(self.git('-C', mirror, 'rev-parse','--is-bare-repository'), 'true')
        (self.project/'package-lock.json').unlink()
        sha = self.commit()
        self.assertIn('package-lock.json', self.invoke('--sha', sha)['cases'][0]['errors'][0])
        with self.assertRaisesRegex(RuntimeError, 'exercise'):
            with checkout(self.cache, str(self.repo), sha, RunControl(10)) as work:
                self.assertEqual((work/'native/A.spec.ts').read_text(), 'new')
                raise RuntimeError('exercise')
        self.assertFalse(work.exists())

    @unittest.skipUnless(shutil.which('node'), 'Node unavailable')
    def test_child_environment(self):
        secrets = ['TOP_SECRET_HOST_KEY', 'AWS_SECRET_ACCESS_KEY', 'OPENAI_API_KEY',
                   'MINO_UPLOAD_TOKEN', 'CCG_FABRIC_TOKEN', 'APPIUM_SESSION_URL']
        self.env.update(dict.fromkeys(secrets, 'leaked'), CI='0')
        script = self.root/'env.cjs'
        script.write_text("""
const fs = require('node:fs');
const keys = JSON.parse(process.argv[2]);
fs.writeFileSync(__dirname + '/observed', JSON.stringify(keys.filter(k => k in process.env)));
fs.writeFileSync(process.env.MINO_RECEIPT_PATH, JSON.stringify({tests: [{
    file: process.argv[4], status: process.env.CI === '1' ? 'passed' : 'failed',
    duration_ms: 1, assertions: [], errors: [], attachments: []
}]}));
""")
        command = shlex.join(['node', str(script), json.dumps(secrets)])
        result = self.invoke('--cases', 'A', '--playwright-cmd', command)
        self.assertEqual(result['summary']['passed'], 1, result)
        self.assertEqual(json.loads((self.root/'observed').read_text()), [])

    def test_existing_modules(self):
        (self.project/'A.spec.ts').write_text('old')
        modules = self.project/'node_modules'
        modules.mkdir()
        (modules/'tracked').write_text('old')
        self.assertEqual(self.invoke('--sha', self.commit())['summary']['passed'], 2)
        shutil.rmtree(modules)
        external = self.root/'external'
        external.mkdir()
        (external/'keep').touch()
        modules.symlink_to(external)
        self.assertEqual(self.invoke('--sha', self.commit())['summary']['passed'], 2)
        self.assertTrue((external/'keep').is_file())

    def test_prune_active_cache(self):
        self.env['MINO_RUNNER_MAX_DEP_CACHES'] = '2'
        root = self.cache/'deps'
        active, oldest, recent = [root/(letter * 64) for letter in 'abc']
        for entry in (active, oldest, recent):
            (entry/'node_modules').mkdir(parents=True)
        with link_dependencies(self.cache, self.project, active.name, RunControl(5)):
            for index, entry in enumerate((active, oldest, recent), 1):
                os.utime(entry, (index, index))
            result = self.invoke()
            current = root/result['lock_sha256']
            self.assertEqual(result['summary']['passed'], 2, result)
            self.assertEqual({p for p in root.iterdir() if p.is_dir()}, {active, current})
        (recent/'node_modules').mkdir(parents=True)
        os.utime(current, (0, 0))
        self.assertEqual(self.invoke()['summary']['passed'], 2)
        self.assertEqual({p for p in root.iterdir() if p.is_dir()}, {recent, current})
        self.assertGreater(current.stat().st_mtime, 0)

    def test_failed_install(self):
        self.assertEqual(self.invoke(mode='npmfail')['framework_status'], 'error')
        self.assertFalse(any(p.is_dir() for p in (self.cache/'deps').iterdir()))
        self.assertEqual(self.invoke()['summary']['passed'], 2)

    def test_honest_results(self):
        cases = self.invoke('--cases','A,C,D')['cases']
        self.assertEqual([c['status'] for c in cases], ['passed','error','error'])
        self.assertIn('Ambiguous', cases[1]['errors'][0])
        self.assertIn('Missing', cases[2]['errors'][0])
        for mode, reason in [('missing','Missing'),('broken','Malformed'),('invalid','Malformed'),
                             ('empty','Zero'),('partial','Zero')]:
            with self.subTest(mode=mode):
                case = self.invoke(mode=mode)['cases'][1]
                self.assertEqual(case['status'], 'error')
                self.assertIn(reason, case['errors'][0])
        for status in ['failed','skipped']:
            self.assertEqual(self.invoke(mode=status)['summary'][status], 2)

    def test_receipt_duration(self):
        case = self.invoke('--cases', 'A', mode='float')['cases'][0]
        self.assertEqual(case['status'], 'passed')
        self.assertEqual(case['duration_ms'], 8)
        self.assertIs(type(case['duration_ms']), int)
        for mode in ('bool', 'negative', 'string', 'null', 'nan', 'inf'):
            with self.subTest(mode=mode):
                case = self.invoke('--cases', 'A', mode=mode)['cases'][0]
                self.assertEqual(case['status'], 'error')
                self.assertIn('Malformed Playwright receipt', case['errors'][0])

    def test_process_tree(self):
        executable(self.fake, TREE)
        for sig in (signal.SIGTERM, signal.SIGINT, None):
            with self.subTest(sig=sig):
                with subprocess.Popen(self.command('--timeout', '10' if sig else '3'),
                                      stdout=subprocess.PIPE, text=True, env=self.env) as proc:
                    for _ in range(250):
                        if all((self.root/n).exists() and (self.root/n).stat().st_size
                               for n in ('child', 'grand')):
                            break
                        time.sleep(0.02)
                    if sig:
                        proc.send_signal(sig)
                    stdout, _ = proc.communicate(timeout=10)
                    result = self.verify(stdout, proc.returncode)
                self.assertEqual(result['framework_status'], 'cancelled' if sig else 'timed_out')
                for name in ('child','grand'):
                    file = self.root/name
                    self.assertTrue(stopped(int(file.read_text())))
                    file.unlink()

    def test_appium(self):
        try:
            port = free_port()
        except PermissionError:
            return self.appium_socketpair()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', port))
        executable(self.root/'appium', SERVER)
        for platform in ('ios', 'android'):
            result = self.invoke('--platform', platform)
            self.assertEqual(result['summary']['passed'], 2, result)
            self.check_events(platform)
        with patch.dict(os.environ, self.env), self.assertRaisesRegex(ValueError, 'inside'):
            with appium_session('ios', 'first', 'demo', RunControl(10)):
                raise ValueError('inside')
        self.check_events('ios')

    def test_appium_isolation(self):
        executable(self.root/'appium', 'import time; time.sleep(60)')
        derived = set()
        with (
            patch.dict(os.environ, self.env),
            patch('mino_runner.appium_session.free_port',
                  side_effect=[12345, 12345, 12346, 12347, 12348, 12349, 12350]),
            patch('mino_runner.appium_session.request',
                  side_effect=[{'ready': True}, {'sessionId': 'abc'}, None] * 3) as request,
        ):
            for platform, port in [('ios', 12346), ('ios', 12348), ('android', 12350)]:
                with appium_session(platform, 'first', 'demo', RunControl(5)):
                    caps = request.call_args.args[3]['capabilities']['alwaysMatch']
                    if platform == 'ios':
                        self.assertEqual(caps['appium:wdaLocalPort'], port)
                        path = Path(caps['appium:derivedDataPath'])
                        self.assertTrue(path.is_dir())
                        derived.add(path)
                    else:
                        self.assertEqual(caps['appium:systemPort'], port)
                        self.assertNotIn('appium:derivedDataPath', caps)
                self.assertFalse(any(path.exists() for path in derived))
        self.assertEqual(len(derived), 2)

    def test_appium_startup_crash(self):
        executable(self.root/'appium', """
import sys
sys.stderr.write('discard' + 'x' * 500 + 'driver unavailable')
sys.exit(7)
""")
        with (
            patch.dict(os.environ, self.env),
            patch('mino_runner.appium_session.free_port', side_effect=[12345, 12346]),
            patch('mino_runner.appium_session.request', side_effect=ConnectionRefusedError),
            self.assertRaisesRegex(RuntimeError, 'exited during startup.*driver unavailable') as error,
        ):
            with appium_session('ios', 'first', 'demo', RunControl(5)):
                self.fail('unexpected session')
        self.assertNotIn('discard', str(error.exception))

    def test_appium_startup_timeout(self):
        control = RunControl(60)

        def start(*args, stderr, **kwargs):
            stderr.write(b'driver stalled')
            return object()

        with (
            patch.dict(os.environ, self.env),
            patch('mino_runner.appium_session.free_port', side_effect=[12345, 12346]),
            patch('mino_runner.appium_session.subprocess.Popen', side_effect=start) as launch,
            patch('mino_runner.appium_session.stop_group') as stop,
            patch('mino_runner.appium_session.time.monotonic', side_effect=[0, 31]),
            self.assertRaisesRegex(RuntimeError, 'not ready.*driver stalled'),
        ):
            with appium_session('android', 'first', 'demo', control):
                self.fail('unexpected session')
        stop.assert_called_once()
        self.assertTrue(launch.call_args.kwargs['stderr'].closed)

    def test_appium_delete_failure_preserves_original_exception(self):
        executable(self.root/'appium', 'import time\ntime.sleep(60)\n')
        original = Cancelled('inside session')
        with (
            patch.dict(os.environ, self.env),
            patch('mino_runner.appium_session.free_port', side_effect=[12345, 12346] * 3),
            patch('mino_runner.appium_session.request', side_effect=[
                {'ready': True}, {'sessionId': 'abc'}, RemoteDisconnected('closed')
            ]) as request,
            patch('mino_runner.appium_session.stop_group', wraps=stop_group) as stop,
        ):
            with self.assertRaises(Cancelled) as raised:
                with appium_session('ios', 'first', 'demo', RunControl(10)):
                    raise original
        self.assertIs(raised.exception, original)
        request.assert_called_with('DELETE', 'http://127.0.0.1:12345/session/abc', 5)
        stop.assert_called_once()
        proc = stop.call_args.args[0]
        self.assertIsNotNone(proc.returncode)
        with self.assertRaises(ProcessLookupError):
            os.killpg(proc.pid, 0)

    def check_events(self, platform):
        file = self.root/'events'
        events = [json.loads(line) for line in file.read_text().splitlines()]
        file.unlink()
        self.assertEqual([e[:2] for e in events], [['GET','/status'],['POST','/session'],
                                                 ['DELETE','/session/abc']])
        caps = events[1][2]['capabilities']['alwaysMatch']
        ios = platform == 'ios'
        self.assertEqual(caps['appium:automationName'], 'XCUITest' if ios else 'UiAutomator2')
        self.assertEqual(caps['appium:udid'], 'first')
        self.assertEqual(caps['appium:bundleId' if ios else 'appium:appPackage'], 'demo')
        pid, group = events[0][-2:]
        self.assertEqual(pid, group)
        self.assertTrue(stopped(pid))

    def socketpair_http(self, handler):
        # Sandboxed hosts may deny TCP bind. Only replace the connection
        # transport, still parsing actual HTTP requests in http.server.
        def connect(connection):
            address = (connection.host, connection.port)
            client, server = socket.socketpair()

            def handle():
                with server:
                    target = handler[address[1]] if isinstance(handler, dict) else handler
                    target(server, address, None)

            thread = threading.Thread(target=handle, daemon=True)
            thread.start()
            self.addCleanup(thread.join, 2)
            connection.sock = client

        self.enterContext(patch('http.client.HTTPConnection.connect', connect))

    def in_process(self, *args, mode='passed'):
        (self.root/'mode').write_text(mode)
        output = io.StringIO()
        with patch.dict(os.environ, dict(self.env, MODE=mode, no_proxy='*')), redirect_stdout(output):
            code = main(list(map(str, self.command(*args)[3:])))
        return self.verify(output.getvalue(), code)

    def appium_socketpair(self):
        root = self.root
        executable(root/'appium', """
import os, sys, time
from pathlib import Path
assert sys.argv[1:] == ['--port', '12345']
(Path(os.environ['ROOT'])/'server').write_text(f'{os.getpid()} {os.getpgrp()}')
time.sleep(60)
""")
        class Handler(BaseHTTPRequestHandler):
            def process(self):
                if not (root/'server').exists() or not (root/'server').stat().st_size:
                    self.send_error(503)
                    return
                pid, group = map(int, (root/'server').read_text().split())
                body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or '{}')
                with (root/'events').open('a') as f:
                    print(json.dumps([self.command, self.path, body, pid, group]), file=f)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"value":{"ready":true,"sessionId":"abc"}}')

            do_GET = do_POST = do_DELETE = process

            def log_message(self, *args):
                pass

        self.socketpair_http(Handler)
        with patch('mino_runner.appium_session.socket.socket') as sock:
            instance = sock.return_value.__enter__.return_value
            instance.getsockname.return_value = ('127.0.0.1', 12345)
            self.assertEqual(free_port(), 12345)
            instance.bind.assert_called_once_with(('127.0.0.1', 0))
        with patch('mino_runner.appium_session.free_port', side_effect=[12345, 12346] * 3):
            for platform in ('ios', 'android'):
                result = self.in_process('--platform', platform)
                self.assertEqual(result['summary']['passed'], 2, result)
                self.check_events(platform)
                (root/'server').unlink()
            with patch.dict(os.environ, self.env), self.assertRaisesRegex(ValueError, 'inside'):
                with appium_session('ios', 'first', 'demo', RunControl(10)):
                    raise ValueError('inside')
            self.check_events('ios')

    def test_presigned_upload(self):
        calls = []
        payload = bytes(range(256)) * 600
        (self.project / 'file.zip').write_bytes(payload)
        item = dict(path='file.zip', name='archive', mime='application/zip')
        meta = dict(name='archive', mime='application/zip', size=len(payload),
                    sha256=hashlib.sha256(payload).hexdigest())
        artifact = dict(meta, artifact_id='id', url='https://example.invalid/file')

        class Storage(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_PUT(self):
                body = self.rfile.read(int(self.headers['Content-Length']))
                calls.append((self.path, self.headers.get('Authorization'),
                              self.headers.get('X-Signed'), body))
                self.send_response(403 if scenario == 'put' else 204)
                self.end_headers()

        class API(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers['Content-Length']))
                calls.append((self.path, self.headers.get('Authorization'),
                              self.headers.get_content_type(), json.loads(body)))
                if self.path == '/api/upload/presign':
                    if scenario == 'presign':
                        self.send_error(401)
                        return
                    data = dict(mode='unknown' if scenario == 'mode' else 'presigned_put',
                                upload_url=f'http://127.0.0.1:{storage_port}/obj?sig=abc',
                                headers={'X-Signed': 'yes'}, commit_url='commit')
                elif self.path == '/api/commit':
                    if scenario == 'commit':
                        self.send_error(404)
                        return
                    data = artifact.copy()
                    if scenario in ('sha256', 'size'):
                        data[scenario] = 0
                else:
                    self.send_error(400)
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(dict(ok=scenario != 'reject', data=data)).encode())

        try:
            api = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), API))
            storage = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Storage))
        except PermissionError:
            api_port, storage_port = 12345, 12346
            self.socketpair_http({api_port: API, storage_port: Storage})
        else:
            api_port, storage_port = api.server_port, storage.server_port
            for server in (api, storage):
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                self.addCleanup(thread.join)
                self.addCleanup(server.shutdown)

        expected = [
            ('/api/upload/presign', 'Bearer secret', 'application/json', dict(meta, case_id='A')),
            ('/obj?sig=abc', None, 'yes', payload),
            ('/api/commit', 'Bearer secret', 'application/json', {}),
        ]
        for scenario, count in [('ok', 3), ('presign', 1), ('reject', 1), ('mode', 1),
                                ('put', 2), ('commit', 3), ('sha256', 3), ('size', 3)]:
            with self.subTest(scenario=scenario), patch.dict(os.environ, no_proxy='*'):
                calls.clear()
                case = dict(case_id='A', artifacts=[], upload_errors=[])
                collect(case, [item], self.project, f'http://127.0.0.1:{api_port}/api/upload',
                        'secret', RunControl(10))
                self.assertEqual(calls, expected[:count])
                if scenario == 'ok':
                    self.assertEqual(case['upload_errors'], [])
                    self.assertEqual(case['artifacts'], [artifact])
                else:
                    self.assertEqual(case['artifacts'], [])
                    self.assertEqual(len(case['upload_errors']), 1)

    def test_upload(self):
        received = []
        presigns = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers['Content-Length']))
                if self.path.endswith('/presign'):
                    presigns.append(self.path)
                    if self.path == '/choose/presign':
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b'{"ok":true,"data":{"mode":"multipart","upload_url":"ok"}}')
                    else:
                        self.send_error(404)
                    return
                headers = f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode()
                msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(headers + body)
                parts = {p.get_param('name', header='content-disposition'): p.get_payload(decode=True)
                         for p in msg.iter_parts()}
                received.append((self.headers.get('Authorization'), parts))
                digest = hashlib.sha256(parts['file']).hexdigest()
                if digest != parts['sha256'].decode():
                    self.send_error(400)
                    return
                if self.path == '/500':
                    self.send_error(500)
                    return
                data = dict(artifact_id='id', name=parts['name'].decode(), mime=parts['mime'].decode(),
                            size=len(parts['file']), sha256=digest, url='https://example.invalid/file')
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'broken' if self.path == '/bad' else
                                 json.dumps(dict(ok=self.path == '/ok', data=data)).encode())

        try:
            server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        except PermissionError:
            self.socketpair_http(Handler)
            port = 12345
        else:
            port = server.server_port
            self.addCleanup(server.server_close)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(thread.join)
            self.addCleanup(server.shutdown)
        for endpoint, mode in [('choose','passed'), ('ok','passed'), ('500','failed'), ('reject','passed'), ('bad','passed')]:
            with redirect_stderr(io.StringIO()) as diagnostics:
                result = self.in_process('--cases', 'A', '--upload-token', 'secret', '--upload-url',
                                         f'http://127.0.0.1:{port}/{endpoint}', mode=mode)
            self.assertEqual('Runner receipt upload failed' in diagnostics.getvalue(),
                             endpoint not in ('ok', 'choose'))
            case = result['cases'][0]
            self.assertEqual(case['status'], mode, result)
            self.assertEqual(presigns, [f"/{endpoint}/presign"] * 3)
            presigns.clear()
            self.assertEqual(len(received), 3)
            auth, receipt = received.pop()
            self.assertEqual(auth, 'Bearer secret')
            self.assertEqual(receipt['case_id'], b'_run')
            self.assertEqual(receipt['name'], b'_runner_result.json')
            self.assertEqual(receipt['mime'], b'application/json')
            self.assertEqual(receipt['file'], json.dumps(result, separators=(',', ':')).encode())
            for (auth, fields), mime in zip(received, [b'image/png', b'application/zip']):
                self.assertEqual(auth, 'Bearer secret')
                self.assertEqual(set(fields), {'case_id','name','mime','sha256','file'})
                self.assertEqual(fields['case_id'], b'A')
                self.assertEqual(fields['mime'], mime)
                self.assertEqual(fields['file'], b'abc'+fields['name'])
            received.clear()
            if endpoint in ('ok', 'choose'):
                self.assertEqual(case['upload_errors'], [])
                self.assertEqual([a['artifact_id'] for a in case['artifacts']], ['id','id'])
            else:
                self.assertFalse(case['artifacts'])
                self.assertEqual(len(case['upload_errors']), 2)
                if endpoint == '500':
                    self.assertIn('500', case['upload_errors'][0])

    @unittest.skipUnless(shutil.which('node'), 'Node unavailable')
    def test_reporter_node(self):
        receipt = self.root/'receipt'
        reporter = self.root/'reporter.cjs'
        reporter.write_text(REPORTER)
        subprocess.run(['node', '-e', """
const Reporter = require(process.argv[1]);
const r = new Reporter();
r.onTestEnd({location:{file:'A.spec.ts'}}, {
  status:'failed',duration:7.6,errors:[{message:'bad'}],
  steps:[{category:'hook',steps:[
    {category:'expect',title:'first',location:{line:7}},
    {category:'expect',title:'second',error:{message:'bad'}}]}],
  attachments:[{name:'trace',contentType:'application/zip',path:'trace.zip'},
               {name:'shot',contentType:'image/png',body:Buffer.from('abc')},
               {name:'ignored',contentType:'text/plain',path:'x'}]});
r.onEnd({status:'failed'});
""", reporter], check=True, env=dict(self.env, MINO_RECEIPT_PATH=str(receipt)))
        test = json.loads(receipt.read_text())['tests'][0]
        self.assertEqual(test['duration_ms'], 8)
        self.assertIs(type(test['duration_ms']), int)
        self.assertEqual(test['assertions'], [
            dict(title='first', line=7, passed=True, error=None),
            dict(title='second', line=None, passed=False, error='bad')])
        self.assertEqual(test['errors'], ['bad'])
        self.assertEqual(len(test['attachments']), 2)
        self.assertEqual(Path(test['attachments'][1]['path']).read_bytes(), b'abc')

    def test_default_node_command(self):
        executable(self.root/'node', """
import sys
from pathlib import Path
cli = Path(sys.argv.pop(1))
assert cli.parts[-4:] == ('node_modules','@playwright','test','cli.js')
""" + FAKE)
        result = self.invoke('--playwright-cmd', '', '--cases', 'B')
        self.assertEqual(result['summary']['passed'], 1, result)

    def test_device_sn_normalization(self):
        cases = [
            (None, None),
            ('', None),
            ('   ', None),
            ('C6F1BAD9-1234-5678-90AB-CDEF12345678', 'C6F1BAD9-1234-5678-90AB-CDEF12345678'),
            ('local:C6F1BAD9-1234-5678-90AB-CDEF12345678', 'C6F1BAD9-1234-5678-90AB-CDEF12345678'),
            ('nodeA:RF8M12345', 'RF8M12345'),
            ('mac-studio-01:emulator-5554', 'emulator-5554'),
            ('nodeA:192.168.1.10:5555', '192.168.1.10:5555'),
            ('192.168.1.10:5555', '192.168.1.10:5555'),
            ('127.0.0.1:5555', '127.0.0.1:5555'),
            ('localhost:5555', 'localhost:5555'),
            ('phone.local:37215', 'phone.local:37215'),
            ('[::1]:5555', '[::1]:5555'),
            ('aa:bb:cc:dd:ee:ff', 'aa:bb:cc:dd:ee:ff'),
        ]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_device_sn(raw), expected)

        with patch.dict(os.environ, {'FABRIC_DEVICE_SN': 'local:C6F1BAD9-1111-2222-3333-444455556666'}, clear=False):
            parsed = parse_args(['run', '--run-id', 'r1', '--repo', str(self.repo), '--sha', self.sha,
                                 '--platform', 'ios', '--cases', 'A'])
            self.assertEqual(parsed.device_sn, 'C6F1BAD9-1111-2222-3333-444455556666')
        parsed_tcp = parse_args(['run', '--run-id', 'r1', '--repo', str(self.repo), '--sha', self.sha,
                                 '--platform', 'android', '--cases', 'A', '--device-sn', '192.168.1.10:5555'])
        self.assertEqual(parsed_tcp.device_sn, '192.168.1.10:5555')

    def test_mobile_env_passing_and_normalized_appium_udid(self):
        self.assertEqual(
            mobile_device_env('ios', 'local:C6F1BAD9-AAAA'),
            {
                'DEVICE_SN': 'C6F1BAD9-AAAA',
                'MINO_DEVICE_SN': 'C6F1BAD9-AAAA',
                'APPIUM_UDID': 'C6F1BAD9-AAAA',
                'IOS_UDID': 'C6F1BAD9-AAAA',
                'SIMULATOR_UDID': 'C6F1BAD9-AAAA',
            },
        )
        self.assertEqual(
            mobile_device_env('android', 'nodeA:RF8M12345'),
            {
                'DEVICE_SN': 'RF8M12345',
                'MINO_DEVICE_SN': 'RF8M12345',
                'APPIUM_UDID': 'RF8M12345',
                'ANDROID_SERIAL': 'RF8M12345',
            },
        )
        self.assertEqual(
            mobile_device_env('android', '192.168.1.10:5555'),
            {
                'DEVICE_SN': '192.168.1.10:5555',
                'MINO_DEVICE_SN': '192.168.1.10:5555',
                'APPIUM_UDID': '192.168.1.10:5555',
                'ANDROID_SERIAL': '192.168.1.10:5555',
            },
        )

        # Verify appium_session strips node prefix before setting appium:udid and yields mobile env vars.
        executable(self.root/'appium', 'import time; time.sleep(60)')
        scenarios = [
            ('ios', 'local:C6F1BAD9-BBBB', 'C6F1BAD9-BBBB', 'IOS_UDID'),
            ('android', 'nodeA:RF8M12345', 'RF8M12345', 'ANDROID_SERIAL'),
            ('android', '192.168.1.10:5555', '192.168.1.10:5555', 'ANDROID_SERIAL'),
        ]
        with (
            patch.dict(os.environ, self.env),
            patch('mino_runner.appium_session.free_port', side_effect=[12345, 12346] * len(scenarios)),
            patch('mino_runner.appium_session.request',
                  side_effect=[{'ready': True}, {'sessionId': 'abc'}, None] * len(scenarios)) as req,
        ):
            for platform, raw_sn, expected_udid, platform_key in scenarios:
                with self.subTest(platform=platform, raw_sn=raw_sn):
                    with appium_session(platform, raw_sn, 'demo', RunControl(5)) as extra:
                        caps = req.call_args.args[3]['capabilities']['alwaysMatch']
                        self.assertEqual(caps['appium:udid'], expected_udid)
                        self.assertEqual(extra['MINO_DEVICE_SN'], expected_udid)
                        self.assertEqual(extra['APPIUM_UDID'], expected_udid)
                        self.assertEqual(extra[platform_key], expected_udid)
                        if platform == 'ios':
                            self.assertEqual(extra['SIMULATOR_UDID'], expected_udid)

        # Verify end-to-end child process receives normalized mobile env vars from executor.
        inspector = self.root / 'inspect_env'
        executable(inspector, """
import json, os, sys
from pathlib import Path
root = Path(__file__).parent
keys = ['DEVICE_SN', 'MINO_DEVICE_SN', 'APPIUM_UDID', 'IOS_UDID', 'SIMULATOR_UDID', 'ANDROID_SERIAL', 'APPIUM_SESSION_URL']
(root / 'child_env.json').write_text(json.dumps({k: os.environ.get(k) for k in keys}))
Path(os.environ['MINO_RECEIPT_PATH']).write_text(json.dumps({'tests': [{
    'file': sys.argv[2], 'status': 'passed', 'duration_ms': 1, 'assertions': [], 'errors': [], 'attachments': []
}]}))
""")
        with (
            patch('mino_runner.appium_session.free_port', side_effect=[12345, 12346, 12347, 12348]),
            patch('mino_runner.appium_session.request',
                  side_effect=[{'ready': True}, {'sessionId': 'sess1'}, None,
                               {'ready': True}, {'sessionId': 'sess2'}, None]),
        ):
            res_ios = self.in_process(
                '--platform', 'ios', '--cases', 'A',
                '--device-sn', 'local:C6F1BAD9-CCCC',
                '--playwright-cmd', shlex.quote(str(inspector)),
            )
            self.assertEqual(res_ios['summary']['passed'], 1, res_ios)
            env_ios = json.loads((self.root / 'child_env.json').read_text())
            self.assertEqual(env_ios['DEVICE_SN'], 'C6F1BAD9-CCCC')
            self.assertEqual(env_ios['MINO_DEVICE_SN'], 'C6F1BAD9-CCCC')
            self.assertEqual(env_ios['APPIUM_UDID'], 'C6F1BAD9-CCCC')
            self.assertEqual(env_ios['IOS_UDID'], 'C6F1BAD9-CCCC')
            self.assertEqual(env_ios['SIMULATOR_UDID'], 'C6F1BAD9-CCCC')
            self.assertTrue(env_ios['APPIUM_SESSION_URL'].endswith('/session/sess1'))

            res_android = self.in_process(
                '--platform', 'android', '--cases', 'A',
                '--device-sn', 'nodeA:RF8M99999',
                '--playwright-cmd', shlex.quote(str(inspector)),
            )
            self.assertEqual(res_android['summary']['passed'], 1, res_android)
            env_android = json.loads((self.root / 'child_env.json').read_text())
            self.assertEqual(env_android['DEVICE_SN'], 'RF8M99999')
            self.assertEqual(env_android['MINO_DEVICE_SN'], 'RF8M99999')
            self.assertEqual(env_android['APPIUM_UDID'], 'RF8M99999')
            self.assertEqual(env_android['ANDROID_SERIAL'], 'RF8M99999')
            self.assertTrue(env_android['APPIUM_SESSION_URL'].endswith('/session/sess2'))

    def test_check_reports_simulators_and_mobile_tools(self):
        for name in ('node', 'npm', 'git', 'adb', 'npx', 'appium'):
            executable(self.root / name, "print('v2.0.0')")
        executable(self.root / 'xcrun', """
import json, sys
if sys.argv[1:] == ['--version']:
    print('xcrun version 72.')
elif sys.argv[1:] == ['simctl', 'list', 'devices', 'available', '-j']:
    print(json.dumps({
        'devices': {
            'com.apple.CoreSimulator.SimRuntime.iOS-18-0': [
                {'udid': 'SIM-SHUTDOWN', 'name': 'iPhone 16', 'state': 'Shutdown', 'isAvailable': True},
                {'udid': 'SIM-BOOTED', 'name': 'iPhone 16 Pro', 'state': 'Booted', 'isAvailable': True},
                {'udid': 'SIM-UNAVAIL', 'name': 'Old', 'state': 'Shutdown', 'isAvailable': False},
            ]
        }
    }))
else:
    sys.exit(1)
""")
        (self.root / 'chromium-99').mkdir()
        env = dict(self.env, PATH=str(self.root), PLAYWRIGHT_BROWSERS_PATH=str(self.root))
        report = json.loads(subprocess.check_output(CLI + ['check', '--json'], env=env))
        self.assertTrue(report['ready'])
        self.assertTrue(report['platforms']['web'])
        self.assertTrue(report['platforms']['ios'])
        self.assertTrue(report['platforms']['android'])
        self.assertTrue(report['tools']['appium']['available'])
        self.assertTrue(report['tools']['adb']['available'])
        self.assertTrue(report['tools']['xcrun']['available'])
        self.assertEqual(report['simulators'], [
            {'udid': 'SIM-BOOTED', 'name': 'iPhone 16 Pro', 'state': 'Booted', 'runtime': 'iOS-18-0'},
            {'udid': 'SIM-SHUTDOWN', 'name': 'iPhone 16', 'state': 'Shutdown', 'runtime': 'iOS-18-0'},
        ])

    def test_package_metadata_and_installer(self):
        runner_dir = Path(__file__).resolve().parents[1]
        repo_dir = runner_dir.parent
        pyproject = tomllib.loads((runner_dir / 'pyproject.toml').read_text(encoding='utf-8'))
        project = pyproject['project']
        self.assertEqual(project['name'], 'mino-runner')
        self.assertEqual(project['version'], mino_runner.__version__)
        self.assertEqual(project['dependencies'], [])
        self.assertEqual(project['scripts']['mino-runner'], 'mino_runner.cli:main')
        installer = runner_dir / 'install.sh'
        self.assertTrue(installer.is_file())
        self.assertTrue(os.access(installer, os.X_OK))
        subprocess.run(['bash', '-n', str(installer)], check=True)
        workflow = repo_dir / '.github' / 'workflows' / 'release-runner.yml'
        self.assertTrue(workflow.is_file())
        workflow_text = workflow.read_text(encoding='utf-8')
        self.assertIn('runner-v*', workflow_text)
        self.assertIn('python -m build', workflow_text)
        self.assertIn('pytest runner/tests', workflow_text)
