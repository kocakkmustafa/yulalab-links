"""WEB-057: ignore-build.sh senaryolari ve PR basligi kapisinin negatif/pozitif testleri.
Ag, Netlify ve build yok; gecici git depolari kullanir. Site deposundaki testle aynidir."""
import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / 'netlify' / 'ignore-build.sh'
SPEC = importlib.util.spec_from_file_location('deploy_title_gate', HERE / 'deploy-title-gate.py')
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)

GIT_ENV = {'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.invalid',
           'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.invalid',
           'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_SYSTEM': os.devnull,
           'GIT_CONFIG_NOSYSTEM': '1', 'PATH': os.environ['PATH'], 'HOME': tempfile.gettempdir()}


def git(repo, *args):
    return subprocess.run(['git', *args], cwd=repo, env=GIT_ENV, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo, message):
    git(repo, 'commit', '--allow-empty', '-q', '-m', message)
    return git(repo, 'rev-parse', 'HEAD')


def run_ignore(repo, context, ref=None):
    env = {'PATH': os.environ['PATH'], 'GIT_CONFIG_GLOBAL': os.devnull, 'HOME': tempfile.gettempdir()}
    if context is not None:
        env['CONTEXT'] = context
    if ref is not None:
        env['COMMIT_REF'] = ref
    return subprocess.run(['sh', str(SCRIPT)], cwd=repo, env=env, capture_output=True, text=True).returncode


class IgnoreBuild(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        git(self.repo, 'init', '-q', '-b', 'main')

    def tearDown(self):
        self.tmp.cleanup()

    def test_production_plain_commit_is_cancelled(self):
        ref = commit(self.repo, 'feat: bir degisiklik')
        self.assertEqual(run_ignore(self.repo, 'production', ref), 0)

    def test_production_skip_netlify_commit_is_cancelled(self):
        ref = commit(self.repo, 'fix: x [skip netlify]')
        self.assertEqual(run_ignore(self.repo, 'production', ref), 0)

    def test_production_release_subject_builds(self):
        ref = commit(self.repo, 'release: 2026-12 ilk yayin')
        self.assertEqual(run_ignore(self.repo, 'production', ref), 1)

    def test_production_merge_commit_with_release_title_line_builds(self):
        ref = commit(self.repo, 'Merge pull request #7 from kocakkmustafa/web/x\n\nrelease: W8siz ilk yayin')
        self.assertEqual(run_ignore(self.repo, 'production', ref), 1)

    def test_release_word_inside_a_line_does_not_build(self):
        ref = commit(self.repo, 'docs: how to release: later')
        self.assertEqual(run_ignore(self.repo, 'production', ref), 0)

    def test_production_release_tag_builds(self):
        ref = commit(self.repo, 'chore: etiketli')
        git(self.repo, 'tag', 'release-2026-12-06')
        self.assertEqual(run_ignore(self.repo, 'production', ref), 1)

    def test_unrelated_tag_does_not_build(self):
        ref = commit(self.repo, 'chore: baska etiket')
        git(self.repo, 'tag', 'v1')
        self.assertEqual(run_ignore(self.repo, 'production', ref), 0)

    def test_non_production_contexts_are_untouched(self):
        ref = commit(self.repo, 'feat: onizleme')
        for context in ('deploy-preview', 'branch-deploy', 'dev', None):
            self.assertEqual(run_ignore(self.repo, context, ref), 1, context)

    def test_unreadable_ref_in_production_is_cancelled(self):
        commit(self.repo, 'feat: var')
        self.assertEqual(run_ignore(self.repo, 'production', '0' * 40), 0)


class PrTitleGate(unittest.TestCase):
    def test_negative(self):
        for title in ('', 'feat: yeni ozellik', 'WEB-062: audit', 'chore: release notes', 'fix: skip netlify'):
            self.assertFalse(gate.check(title)[0], title)

    def test_positive(self):
        for title in ('ci: x [skip netlify]', 'ci: x [Skip Netlify]', 'release: ilk yayin', '  release: bosluklu'):
            self.assertTrue(gate.check(title)[0], title)


if __name__ == '__main__':
    unittest.main()
