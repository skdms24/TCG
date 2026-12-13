"""Opt-in Tailscale access: private originals and mutations remain local-only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from execution import tablet_unified_runtime_v889 as runtime


class PeerAccessTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.config = self.home / '.config/tcg-grader/tailscale-read-peers.txt'
        self.config.parent.mkdir(parents=True)
        p = patch('pathlib.Path.home', return_value=self.home)
        p.start()
        self.addCleanup(p.stop)

    def config_write(self, value='100.96.76.1\n', mode=0o600):
        self.config.write_text(value, encoding='ascii')
        self.config.chmod(mode)

    def request(self, peer='100.96.76.1', path='/index.html', method='GET'):
        return SimpleNamespace(client_address=(peer, 12345), path=path, command=method)

    def test_opt_in(self):
        self.assertFalse(runtime._approved_tailscale_read(self.request()))
        self.config_write()
        for path in ('/', '/index.html?pane=home', '/tablet-unified',
                     '/tablet_market_hub_v881.html', '/tablet-features',
                     '/tablet-events-all', '/api/local-card-images/catalog-links',
                     '/api/local-card-images/display/'+'a'*32):
            self.assertTrue(runtime._approved_tailscale_read(self.request(path=path)), path)

    def test_nonapproved_addresses(self):
        self.config_write()
        for peer in ('100.96.76.2', '127.0.0.1', '192.168.1.5', '8.8.8.8',
                     'invalid', 'fd7a:115c:a1e0::1'):
            self.assertFalse(runtime._approved_tailscale_read(self.request(peer=peer)), peer)

    def test_methods_and_paths(self):
        self.config_write()
        for method in ('POST', 'PUT', 'DELETE', 'HEAD'):
            self.assertFalse(runtime._approved_tailscale_read(self.request(method=method)), method)
        for path in ('/api/local-card-images/delete', '/api/local-card-images/save',
                     '/api/local-card-images/file/'+'a'*32, '/api/local-card-images/auto-start',
                     '/anything', '//other/index.html?pane=home'):
            self.assertFalse(runtime._approved_tailscale_read(self.request(path=path)), path)

    def test_invalid_config(self):
        for raw, mode in [('100.96.76.1\n8.8.8.8\n', 0o600),
                          ('100.96.76.1/32\n', 0o600), ('100.96.76.1\n', 0o644),
                          ('x'*4097, 0o600), ('100.96.76.1\ninvalid\n', 0o600)]:
            self.config_write(raw, mode)
            self.assertFalse(runtime._approved_tailscale_read(self.request()))

    def test_symlink(self):
        other = self.home/'other'
        other.write_text('100.96.76.1\n')
        other.chmod(0o600)
        self.config.symlink_to(other)
        self.assertFalse(runtime._approved_tailscale_read(self.request()))

    def test_revocation(self):
        self.config_write()
        self.assertTrue(runtime._approved_tailscale_read(self.request()))
        self.config.unlink()
        self.assertFalse(runtime._approved_tailscale_read(self.request()))

    def test_real_handler_host_guard_then_peer_gate(self):
        class Base:
            def _require_request_host(self):
                if not self.host_ok:
                    self.code = 421
                return self.host_ok
            def json(self, data, status=200):
                self.code = status
            def do_GET(self):
                self.code = 404

        handler = runtime.make_handler(Base)()
        handler.path = '/index.html'
        handler.command = 'GET'
        handler.client_address = ('100.96.76.1', 12345)
        handler.host_ok = True
        handler.directory = str(self.home)
        handler.do_GET()
        self.assertEqual(handler.code, 403)
        self.config_write()
        with patch('execution.tablet_menu_shell_v903.compose', return_value='test page') as compose:
            with patch.object(runtime, 'send_html', side_effect=lambda h, page: setattr(h, 'code', 200)):
                handler.do_GET()
                self.assertEqual(handler.code, 200)
                self.assertEqual(compose.call_count, 1)
                handler.host_ok = False
                handler.do_GET()
                self.assertEqual(handler.code, 421)
                self.assertEqual(compose.call_count, 1)
                handler.host_ok = True
                handler.client_address = ('100.96.76.2', 12345)
                handler.do_GET()
                self.assertEqual(handler.code, 403)
                self.assertEqual(compose.call_count, 1)
                handler.client_address = ('127.0.0.1', 12345)
                handler.do_GET()
                self.assertEqual(handler.code, 200)
                self.assertEqual(compose.call_count, 2)
