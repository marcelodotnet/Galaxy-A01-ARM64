"""Regression tests for the v0.2.0 Google Play manifest, framework overlay and sysconfig (blocker 4)."""
import hashlib
import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / 'patches' / 'a01q-gapps-core-v0.2.0.json').read_text(encoding='utf-8'))
OVERLAY = ROOT / 'overlays' / 'A01GmsConfigOverlay'
SYSCONFIG = ROOT / 'config' / 'gapps' / 'a01q-gms-system-update.xml'
ANDROID = '{http://schemas.android.com/apk/res/android}'


def overlay_resources():
    kinds = {'string-array': 'array', 'string': 'string', 'bool': 'bool'}
    root = ET.parse(OVERLAY / 'res' / 'values' / 'config.xml').getroot()
    return {f'{kinds[n.tag]}/{n.get("name")}': ([i.text or '' for i in n.findall('item')] if n.tag == 'string-array' else (n.text or ''))
            for n in root}


class OverlayTests(unittest.TestCase):
    def test_nikgapps_overlay_is_not_installed(self):
        self.assertFalse([f for f in MANIFEST['files'] if 'GmsCoreOverlay' in f['dest']])
        self.assertIn('/system/product/overlay/A01GmsConfigOverlay.apk', {f['dest'] for f in MANIFEST['files']})

    def test_every_resource_exists_in_the_android_14_framework(self):
        names = set(overlay_resources())
        self.assertEqual(names, set(MANIFEST['overlay']['resources_verified_in_framework']))
        self.assertFalse(names & set(MANIFEST['overlay']['nikgapps_resources_absent_from_framework']))
        self.assertEqual(len(MANIFEST['overlay']['nikgapps_resources_absent_from_framework']), 12)

    def test_frp_client_is_cleared(self):
        self.assertEqual(overlay_resources()['string/config_persistentDataPackageName'], '')

    def test_optional_defaults_are_not_overridden(self):
        dropped = {'string/config_defaultAutofillService', 'string/config_defaultWallet', 'bool/config_enableAutoPowerModes',
                   'string/config_defaultNetworkRecommendationProviderPackage', 'array/config_locationProviderPackageNames',
                   'string/config_defaultSupervisionProfileOwnerComponent', 'array/config_defaultCloudSearchServices'}
        self.assertFalse(set(overlay_resources()) & dropped)

    def test_play_packages_stay_visible(self):
        resources = overlay_resources()
        self.assertIn('com.android.vending', resources['array/config_forceQueryablePackages'])
        self.assertIn('com.google.android.gms', resources['array/config_forceQueryablePackages'])

    def test_static_framework_overlay(self):
        overlay = ET.parse(OVERLAY / 'AndroidManifest.xml').getroot().find('overlay')
        self.assertEqual(overlay.get(f'{ANDROID}targetPackage'), 'android')
        self.assertEqual(overlay.get(f'{ANDROID}isStatic'), 'true')


class SystemUpdateComponentTests(unittest.TestCase):
    def setUp(self):
        self.root = ET.parse(SYSCONFIG).getroot()

    def test_only_play_services_os_update_components_are_disabled(self):
        overrides = self.root.findall('component-override')
        self.assertEqual([o.get('package') for o in overrides], ['com.google.android.gms'])
        for component in overrides[0].findall('component'):
            full = 'com.google.android.gms' + component.get('class')
            self.assertTrue(full.startswith('com.google.android.gms.update.'), full)
            self.assertEqual(component.get('enabled'), 'false')

    def test_play_store_app_updates_are_untouched(self):
        text = SYSCONFIG.read_text(encoding='utf-8')
        self.assertNotIn('package="com.android.vending"', text)
        self.assertNotIn('finsky', text)
        self.assertTrue(MANIFEST['gms_system_update_components']['play_store_untouched'])

    def test_manifest_installs_the_repository_file(self):
        entry = next(f for f in MANIFEST['files'] if f['source'] == 'repo:config/gapps/a01q-gms-system-update.xml')
        self.assertEqual(entry['dest'], '/system/product/etc/sysconfig/a01q-gms-system-update.xml')
        self.assertEqual(entry['sha256'], hashlib.sha256(SYSCONFIG.read_bytes()).hexdigest())


class ManifestTests(unittest.TestCase):
    def test_files_have_hashes_and_product_destinations(self):
        for entry in MANIFEST['files']:
            with self.subTest(dest=entry['dest']):
                self.assertTrue(entry['dest'].startswith('/system/product/'))
                self.assertRegex(entry['sha256'], r'^[0-9a-f]{64}$')

    def test_result_hashes_are_recorded(self):
        for key in ('system_ext4_with_avb_sha256', 'super_raw_sha256', 'super_sparse_sha256'):
            self.assertRegex(MANIFEST['result'].get(key, ''), r'^[0-9a-f]{64}$')


if __name__ == '__main__':
    unittest.main()
