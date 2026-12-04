"""Validate the dependency-free prototype project without writing build output."""
import json
import pathlib
import plistlib
import re
import xml.etree.ElementTree as ET

root = pathlib.Path(__file__).resolve().parents[1]
project = (root / 'FieldAccuracy.xcodeproj/project.pbxproj').read_text()
identifiers = re.findall(r'^\s*([0-9A-F]{24}) = \{', project, re.M)
assert len(identifiers) == len(set(identifiers)), 'Duplicate project object'
assert set(re.findall(r'\b[0-9A-F]{24}\b', project)) == set(identifiers), 'Missing project object'
sources = re.findall(r'path = "([^"]+\.swift)";', project)
assert set(sources) == {str(p.relative_to(root)) for directory in ('App', 'Sources') for p in (root / directory).rglob('*.swift')}
info = plistlib.loads((root / 'App/Info.plist').read_bytes())
assert info['CFBundleShortVersionString'] == '0.1.1'
assert 'NSLocationWhenInUseUsageDescription' not in info
ET.parse(root / 'FieldAccuracy.xcodeproj/xcshareddata/xcschemes/FieldAccuracy.xcscheme')
site = json.loads((root / 'Fixtures/site.example.json').read_text())
assert site['schemaVersion'] == 1
assert len({point['id'] for point in site['points']}) == len(site['points'])
print('Project references, property list, shared scheme, version, and fixture passed.')
