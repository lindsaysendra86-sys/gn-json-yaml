import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from convert import ConversionError, convert, read_json, yaml_lines


class ConverterTests(unittest.TestCase):
    def setUp(self):
        self.source = json.loads((ROOT / 'examples/vless-ws.json').read_text(encoding='utf-8'))

    def test_authentication_uses_password_not_record_uuid(self):
        n = convert(self.source, 'off')['proxies'][0]
        self.assertEqual(n['uuid'], self.source['password'])
        self.assertNotEqual(n['uuid'], self.source['uuid'])
        self.assertEqual(n['ws-opts']['path'], '/example?ed=2048')
        self.assertEqual(set(convert(self.source, 'off')), {'proxies'})
        self.assertNotIn('skip-cert-verify', n)

    def test_no_authentication_fallback(self):
        for value in [None, '', 'wrong-credential']:
            with self.subTest(value=value):
                self.source['password'] = value
                with self.assertRaises(ConversionError):
                    convert(self.source, 'off')

    def test_missing_tls_requires_user_input(self):
        with self.assertRaises(ConversionError):
            convert(self.source, 'unknown')

    def test_explicit_json_tls_is_usable(self):
        self.source['tls'] = False
        self.assertFalse(convert(self.source, 'unknown')['proxies'][0]['tls'])

    def test_tls_conflict_is_not_overridden(self):
        self.source['tls'] = True
        with self.assertRaises(ConversionError):
            convert(self.source, 'off')

    def test_tls_parameters_and_headers_preserved(self):
        self.source.update(tls=True, peer='sni.example.com', alpn='h2,http/1.1', fp='chrome', obfsParam='{"Host":"ws.example.com","X-Example":"value"}')
        n = convert(self.source, 'on')['proxies'][0]
        self.assertEqual(n['servername'], 'sni.example.com')
        self.assertEqual(n['alpn'], ['h2', 'http/1.1'])
        self.assertEqual(n['ws-opts']['headers']['Host'], 'ws.example.com')
        self.assertEqual(n['ws-opts']['headers']['X-Example'], 'value')

    def test_simple_host_and_udp_false(self):
        self.source.update(obfsParam='ws.example.com:443', udp=0)
        n = convert(self.source, 'off')['proxies'][0]
        self.assertEqual(n['ws-opts']['headers'], {'Host': 'ws.example.com:443'})
        self.assertFalse(n['udp'])

    def test_missing_path_is_not_invented(self):
        del self.source['path']
        with self.assertRaises(ConversionError):
            convert(self.source, 'off')

    def test_unsupported_connection_fields_not_silently_lost(self):
        for field, value in [('publicKey', 'example'), ('chain', 'relay'), ('flow', 'xtls-rprx-vision'), ('allowInsecure', True), ('mystery', 'value')]:
            with self.subTest(field=field):
                source = dict(self.source, **{field: value})
                with self.assertRaises(ConversionError):
                    convert(source, 'off')

    def test_protocol_transport_port_validation(self):
        for field, value in [('type', 'VMess'), ('obfs', 'grpc'), ('port', 0), ('port', 65536), ('port', True), ('port', 443.5), ('host', 'https://example.com')]:
            with self.subTest(field=field, value=value):
                with self.assertRaises(ConversionError):
                    convert(dict(self.source, **{field: value}), 'off')

    def test_duplicate_json_keys_rejected(self):
        with self.assertRaises(ConversionError):
            read_json('{"password":"first","password":"second"}')

    def test_ambiguous_headers_rejected(self):
        for value in ['{"Host":"a.example","host":"b.example"}', '{"X-Example": ["a", "b"]}', 'https://example.com']:
            with self.subTest(value=value):
                with self.assertRaises(ConversionError):
                    convert(dict(self.source, obfsParam=value), 'off')

    def test_values_are_data_not_yaml_structure(self):
        self.source['title'] = 'example: # [quoted] "name"'
        self.source['obfsParam'] = {'on': 'yes', 'Host': 'ws.example.com'}
        output = '\n'.join(yaml_lines(convert(self.source, 'off')))
        self.assertIn('"on": "yes"', output)
        self.assertIn('name: "example:', output)

    def test_cli_private_output_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'node.yaml'
            command = [sys.executable, str(ROOT / 'scripts/convert.py'), '--tls', 'off', '--output', str(output)]
            r = subprocess.run(command, input=json.dumps(self.source), capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(output.exists())
            self.assertNotIn(self.source['password'], r.stdout + r.stderr)
            if os.name == 'posix':
                self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            original = output.read_bytes()
            r = subprocess.run(command, input=json.dumps(self.source), capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertEqual(output.read_bytes(), original)

    def test_invalid_input_does_not_create_output_or_echo_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'node.yaml'
            self.source['password'] = 'secret-example-not-a-uuid'
            r = subprocess.run([sys.executable, str(ROOT / 'scripts/convert.py'), '--tls', 'off', '--output', str(output)], input=json.dumps(self.source), capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertFalse(output.exists())
            self.assertNotIn(self.source['password'], r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
