"""Infer coarse activity names from bounded samples. Never copy user text or paths."""
from collections import Counter
import re

# Prefer a requested deliverable over incidental tool activity.
IMPLEMENT = r'(?:구현|구축)(?!하지\s*(?:마|말))(?:해|하|부터|과|을|까지|[ ,·]|$)|(?<!not )\bimplement\b'
# Each source contributes at most one vote per label per event.
PATTERNS = {
    'implementation': IMPLEMENT,
    'installation': r'설치|\binstall(?:ation)?\b',
    'skills': r'스킬|\bskills?\b',
    'android': r'android|안드로이드|\badb\b|gradlew|play store|\.a(?:pk|ab)\b',
    'ios': r'\bios\b|iphone|아이폰|xcodebuild|devicectl|simctl|\.ipa\b|\.swift\b',
    'device': r'실기기|시뮬레이터|physical device|emulator|simctl|devicectl|\badb\b|xcuitest|uiautomator',
    'release': r'배포|심사|출시|app store|play console|testflight|eas submit|release\b|publish|deploy',
    'build': r'빌드|build\b|gradlew|assemble|bundlerelease|\.a(?:pk|ab)\b|\.ipa\b',
    'data': r'데이터|dataset|\.csv\b|\.sql\b|\.geojson\b|sqlite|parquet|data validation',
    'validation': r'검증|정확도|validate|validation|accuracy|테스트|\btest\b|pytest|unittest',
    'map': r'지도|mapkit|mapbox|maplibre|mapview|map rendering|\.geojson\b',
    'debug': r'버그|오류|디버깅|크래시|debug|crash|traceback|logcat|\bfix\b',
    'design': r'디자인|아이콘|로고|icon design|logo|figma|\.svg\b|\.css\b',
    'web': r'웹사이트|홈페이지|landing page|playwright|\.tsx\b|\.html\b',
    'docs': r'문서|readme|documentation|\.md\b',
    'research': r'조사|리서치|research|web__run|search_query',
    'git': r'git (?:diff|commit|push|merge|status)|gh pr\b',
    'automation': r'자동화|workflow|cron\b|\.github/workflows',
}
RULES = {key: re.compile(pattern) for key, pattern in PATTERNS.items()}


class Activity:
    def __init__(self):
        self.votes = Counter()
        self.requests = set()
        self.samples = 0

    def observe(self, text, request=False):
        # Limit work even on turns with thousands of tool calls.
        if not isinstance(text, str) or (not request and self.samples >= 48):
            return
        if not request:
            self.samples += 1
        sample = text[:1600].lower()
        labels = {k for k, rule in RULES.items() if rule.search(sample)}
        if request:
            self.requests.update(labels)
        self.votes.update(labels)

    def title(self):
        if not self.votes:
            return {}
        if 'implementation' in self.requests:
            phases = ['implementation']
            if 'installation' in self.requests:
                phases.append('installation')
            if 'validation' in self.requests:
                phases.append('validation')
            area = next((a for a in ('skills','automation','map','web','data','android','ios')
                         if a in self.requests), '')
            return {'activity': ' '.join(filter(None, (area, ' + '.join(phases)))), 'basis':'request'}
        scores = {k:min(n, 4) + 4*(k in self.requests) for k,n in self.votes.items()}
        def strongest(keys):
            return max((k for k in keys if k in scores), key=scores.get, default=None)
        platform = strongest(('android','ios'))
        if platform and scores.get('ios') == scores.get('android'):
            platform = 'mobile'
        area = strongest(('map','data','design','web','automation','docs','git'))
        action = strongest(('debug','device','release','build','validation','research','design'))
        words = {'device':'device checks', 'debug':'debugging','release':'release',
                 'validation':'validation','build':'build','research':'research','design':'design'}
        if platform and action in ('release','build','device'):
            area = platform
        elif platform and not area:
            area = platform
        if action == area:
            area = None
        if area == 'git' and action:
            area = platform
        label = ' '.join(x for x in (area,words.get(action)) if x)
        return {'activity': label, 'basis':'request' if self.requests else 'tool'} if label else {}
