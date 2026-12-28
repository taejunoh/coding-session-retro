import unittest

from check_commands import has_check


class CheckCommandsTest(unittest.TestCase):
    def test_existing_checks(self):
        for cmd in ('npm test', 'npm run test -- --ci', 'pytest -q', 'node --test',
                    'cargo test', 'go test ./...', 'git diff --check', 'npx playwright test'):
            with self.subTest(cmd=cmd):
                self.assertTrue(has_check(cmd))

    def test_python_and_mobile(self):
        for cmd in ('python3 -B -m unittest discover -s scripts',
                    '/venv/bin/python3.12 -I -m unittest', 'python -m pytest -q',
                    'xcodebuild -scheme App -destination "platform=iOS Simulator" test',
                    'xcrun xcodebuild test-without-building',
                    './gradlew test', './gradlew :app:testDebugUnitTest --info',
                    'gradle :feature:connectedDebugAndroidTest', './gradlew check',
                    'flutter test test/widget_test.dart', 'swift test --parallel'):
            with self.subTest(cmd=cmd):
                self.assertTrue(has_check(cmd))

    def test_shell_and_wrapper(self):
        for cmd in ('cd app && CI=1 ./gradlew testReleaseUnitTest | tee out',
                    'pwd\nswift test', 'cd app; python3 -B -m unittest',
                    'text(await tools.exec_command({cmd:"flutter test"}))',
                    "await tools.exec_command({cmd: 'npm test'})",
                    'await tools.exec_command({cmd:`cd repo && xcodebuild test`})'):
            with self.subTest(cmd=cmd):
                self.assertTrue(has_check(cmd))

    def test_non_checks(self):
        for cmd in ('echo "npm test && pytest"', '# pytest', 'ls # xcodebuild test',
                    "cat <<'EOF'\npytest\nEOF", 'cat docs/pytest.md', 'npm run test-build',
                    'python3 sample.py -m unittest', 'python3 -c "import unittest"',
                    'xcodebuild build-for-testing', 'xcodebuild -scheme test build',
                    './gradlew assembleDebug -x test', './gradlew :app:testClasses',
                    'flutter build apk', 'swift build --build-tests', 'git diff --checklist',
                    'await tools.exec_command({cmd:"echo pytest"})', "pytest 'unfinished"):
            with self.subTest(cmd=cmd):
                self.assertFalse(has_check(cmd))
