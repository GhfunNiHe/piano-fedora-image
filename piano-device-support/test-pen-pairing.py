# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Copyright (c) 2026 GhfunNiHe. Licensed under MITNC-1.1 or later.
"""Exercise the patched Fedora controller with asynchronous BlueZ replies."""
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch


spec = importlib.util.spec_from_file_location('radio', Path('device/bluetooth/piano-pen-radio.py'))
radio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(radio)


class PairingTest(unittest.TestCase):
    address = '02:00:00:00:00:01'
    adapter = '/org/bluez/hci0'
    pen = adapter + '/dev_02_00_00_00_00_01'

    def setUp(self):
        self.calls = []
        self.timers = {}
        self.magnet = self.enterContext(patch.object(radio, 'magnetic_address', return_value=self.address))
        modules = {'gi.repository': Mock(), 'pyudev': Mock()}
        with patch.dict(sys.modules, modules), patch.object(radio.Controller, 'open_dock'), \
                patch.object(radio.Controller, 'query'), patch.object(radio, 'screen_on'):
            self.app = app = radio.Controller({})
        app.GLib.Variant.side_effect = lambda signature, value: value
        app.Gio.io_error_quark.return_value = 'io-error'
        app.Gio.IOErrorEnum.TIMED_OUT = 'timed-out'
        app.Gio.DBusError.get_remote_error.side_effect = lambda error: getattr(error, 'remote', None)
        app.GLib.timeout_add_seconds.side_effect = self.arm
        app.GLib.source_remove.side_effect = self.timers.pop
        app.call = self.call
        app.set_dock(True)
        app.refresh_address()
        app.agent_ready = True
        self.device = {'Adapter': self.adapter, 'Address': self.address}
        app.objects = {self.adapter: {radio.ADAPTER: {'Powered': True}},
                       self.pen: {radio.DEVICE: self.device}}

    def arm(self, delay, callback):
        key = object()
        self.timers[key] = callback
        return key

    def call(self, path, interface, method, args=None, done=None, **kwargs):
        self.calls.append((method, done))

    def reply(self, method, success=True, result=None):
        self.assertEqual([name for name, _ in self.calls], [method])
        self.calls.pop()[1](result, success)

    @staticmethod
    def error(remote=None, timeout=False):
        return Mock(remote=remote, message=remote or 'Timeout was reached',
                    matches=lambda domain, code: timeout and (domain, code) == ('io-error', 'timed-out'))

    def snapshot(self):
        self.reply('GetManagedObjects', True, Mock(unpack=lambda: (self.app.objects,)))

    def change(self, **values):
        self.app.properties_changed(None, None, self.pen, None, None,
                                    Mock(unpack=lambda: (radio.DEVICE, values, [])))

    def redock(self):
        self.app.set_dock(False)
        self.app.reconcile()
        self.app.set_dock(True)
        self.app.refresh_address()
        self.app.reconcile()

    def test_scan_stops_before_connect_then_pair(self):
        app = self.app
        del app.objects[self.pen]
        app.reconcile()
        self.reply('SetDiscoveryFilter')
        self.reply('StartDiscovery')
        app.objects[self.pen] = {radio.DEVICE: self.device}
        app.reconcile()
        app.reconcile()
        self.reply('StopDiscovery')
        self.change(Connected=True)
        self.change(ServicesResolved=True)
        self.reply('Connect')
        self.redock()
        self.change(Connected=False, ServicesResolved=False)
        self.change(Connected=True)
        self.change(Bonded=True)
        self.change(Paired=True, ServicesResolved=True)
        self.reply('Pair')
        self.assertFalse(self.calls or self.timers)

    def test_disconnect_after_success_only_reconnects_on_dock(self):
        self.device.update(Paired=True, Bonded=True)
        self.app.reconcile()
        self.device.update(Connected=True, ServicesResolved=True)
        self.reply('Connect')
        self.device.update(Connected=False, ServicesResolved=False)
        self.app.reconcile()
        self.app.set_dock(False)
        self.reply('Connect', False)
        self.app.reconcile()
        self.assertFalse(self.calls or self.timers)

    def test_redock_while_previous_scan_stops(self):
        del self.app.objects[self.pen]
        self.app.reconcile()
        self.reply('SetDiscoveryFilter')
        self.reply('StartDiscovery')
        self.app.set_dock(False)
        self.app.set_dock(True)
        self.app.refresh_address()
        self.app.reconcile()
        self.reply('StopDiscovery')
        self.reply('SetDiscoveryFilter')
        self.reply('StartDiscovery')
        self.assertEqual(len(self.timers), 1)

    def test_pen_appears_while_setting_filter(self):
        app = self.app
        app.start_scan(self.adapter)
        app.reconcile()
        self.reply('SetDiscoveryFilter')
        self.reply('Connect', False)
        app.reconcile()
        self.assertFalse(self.calls)
        app.set_dock(False)
        self.assertFalse(self.timers)

    def test_bounded_pair_failures_keep_record(self):
        self.device.update(Connected=True, ServicesResolved=True)
        self.app.reconcile()
        for i in range(3):
            self.reply('Pair', False)
            self.app.reconcile()
            self.assertFalse(self.calls)
            if i < 2:
                self.timers.popitem()[1]()
        self.assertFalse(self.timers)
        self.redock()
        self.change(Paired=True)
        self.reply('Pair')
        self.assertFalse(self.calls or self.timers)

    def test_redock_waits_for_previous_connect(self):
        self.app.reconcile()
        self.redock()
        self.change(Connected=True)
        self.reply('Connect')
        self.change(ServicesResolved=True)
        self.change(Paired=True)
        self.reply('Pair')
        self.assertFalse(self.calls or self.timers)

    def test_connect_success_before_properties(self):
        self.app.reconcile()
        self.reply('Connect')
        self.redock()
        self.snapshot()
        self.assertFalse(self.calls)
        self.change(Connected=True)
        self.change(Paired=True)
        self.reply('Pair')
        self.assertFalse(self.calls or self.timers)

    def test_connect_timeout_and_redock_do_not_overlap(self):
        self.app.reconcile()
        self.redock()
        self.reply('Connect', False, self.error(timeout=True))
        self.snapshot()
        self.redock()
        self.change(Connected=True)
        self.assertFalse(self.calls)
        self.assertEqual(self.app.failures, 0)
        self.change(ServicesResolved=True)
        self.change(Bonded=True, Paired=True)
        self.reply('Pair')
        self.assertFalse(self.calls or self.timers)

    def test_connect_busy_resolves_from_snapshot(self):
        self.app.reconcile()
        self.reply('Connect', False, self.error('org.bluez.Error.InProgress'))
        self.device.update(Connected=True, ServicesResolved=True)
        self.snapshot()
        self.change(Paired=True)
        self.reply('Pair')
        self.assertFalse(self.calls or self.timers)

    def test_lost_confirmation_can_retry_after_reattach(self):
        self.device.update(Paired=True, Bonded=True)
        self.app.reconcile()
        self.reply('Connect', False, self.error('org.bluez.Error.InProgress'))
        self.snapshot()
        self.timers.popitem()[1]()
        self.snapshot()
        self.assertFalse(self.calls or self.timers)
        self.redock()
        self.change(Connected=True, ServicesResolved=True)
        self.reply('Connect')
        self.assertFalse(self.calls or self.timers)

    def test_disappearing_pen_clears_wait_and_scans_again(self):
        self.change(Connected=True)
        self.reply('Pair', False, self.error('org.bluez.Error.InProgress'))
        self.snapshot()
        self.app.objects_changed(None, None, None, None, 'InterfacesRemoved',
                                 Mock(unpack=lambda: (self.pen, [radio.DEVICE])))
        self.assertFalse(self.timers)
        self.reply('SetDiscoveryFilter')
        self.reply('StartDiscovery')
        self.assertEqual(len(self.timers), 1)

    def test_removed_device_reply_cannot_complete_new_request(self):
        self.app.reconcile()
        _, late = self.calls.pop()
        self.app.objects_changed(None, None, None, None, 'InterfacesRemoved',
                                 Mock(unpack=lambda: (self.pen, [radio.DEVICE])))
        self.reply('SetDiscoveryFilter')
        self.reply('StartDiscovery')
        self.app.objects[self.pen] = {radio.DEVICE: self.device}
        self.app.reconcile()
        self.reply('StopDiscovery')
        late(None, False)
        self.change(Connected=True, Paired=True, ServicesResolved=True)
        self.reply('Connect')
        self.assertFalse(self.calls or self.timers)

    def test_new_pen_does_not_inherit_wait(self):
        self.app.reconcile()
        self.reply('Connect', False, self.error('org.bluez.Error.InProgress'))
        self.snapshot()
        self.magnet.return_value = '02:00:00:00:00:02'
        self.redock()
        self.assertFalse(self.timers)
        self.reply('SetDiscoveryFilter')
        self.reply('StartDiscovery')

    def test_pair_busy_disconnect_allows_new_connection(self):
        self.change(Connected=True)
        self.reply('Pair', False, self.error('org.bluez.Error.InProgress'))
        self.snapshot()
        self.change(Connected=False)
        self.change(Connected=True)
        self.reply('Connect')
        self.change(Bonded=True)
        self.reply('Pair')
        self.assertFalse(self.calls or self.timers)

    def test_pair_busy_waits_for_bond_even_across_redock(self):
        self.change(Connected=True)
        self.reply('Pair', False, self.error('org.bluez.Error.InProgress'))
        self.reply('GetManagedObjects', True, Mock(unpack=lambda: (self.app.objects,)))
        self.redock()
        self.change(ServicesResolved=True)
        self.assertEqual(self.app.failures, 0)
        self.assertFalse(self.calls)
        self.change(Bonded=True)
        self.change(Paired=True)
        self.assertFalse(self.calls or self.timers)

    def test_pair_success_waits_for_paired_property_before_connect(self):
        self.change(Connected=True)
        self.reply('Pair')
        self.reply('GetManagedObjects', True, Mock(unpack=lambda: (self.app.objects,)))
        self.assertFalse(self.calls)
        self.redock()
        self.assertFalse(self.calls)
        self.change(Bonded=True, Paired=True)
        self.assertFalse(self.calls or self.timers)

    def test_connect_busy_waits_for_service_discovery(self):
        self.app.reconcile()
        self.change(Connected=True)
        self.reply('Connect', False, self.error('org.bluez.Error.InProgress'))
        self.reply('GetManagedObjects', True, Mock(unpack=lambda: (self.app.objects,)))
        self.assertFalse(self.calls)
        self.assertEqual(self.app.failures, 0)
        self.change(ServicesResolved=True)
        self.change(Paired=True)
        self.reply('Pair')
        self.assertFalse(self.calls or self.timers)

    def test_timeout_waits_for_late_bond(self):
        self.change(Connected=True)
        self.reply('Pair', False, self.error(timeout=True))
        self.redock()
        self.change(ServicesResolved=True)
        self.change(Bonded=True)
        self.reply('GetManagedObjects', True, Mock(unpack=lambda: (self.app.objects,)))
        self.assertFalse(self.calls or self.timers)
        self.change(Connected=False, ServicesResolved=False)
        self.change(Connected=True, ServicesResolved=True)
        self.reply('Connect')
        self.assertFalse(self.calls or self.timers)

    def test_success_before_properties_holds_link_during_refresh(self):
        self.change(Connected=True)
        self.reply('Pair')
        self.change(ServicesResolved=True)
        self.redock()
        self.change(Bonded=True)
        self.reply('GetManagedObjects', True, Mock(unpack=lambda: (self.app.objects,)))
        self.assertFalse(self.calls or self.timers)

    def test_owner_change_drops_only_old_request(self):
        self.app.reconcile()
        _, late = self.calls.pop()
        self.app.owner_changed(None, None, None, None, None,
                               Mock(unpack=lambda: ('org.bluez', 'old', 'new')))
        self.device.update(Paired=True, Bonded=True)
        objects = {self.adapter: {radio.ADAPTER: {'Powered': True}},
                   self.pen: {radio.DEVICE: self.device}}
        self.reply('GetManagedObjects', True, Mock(unpack=lambda: (objects,)))
        late(None, False)
        self.change(Connected=True, ServicesResolved=True)
        self.reply('Connect')
        self.assertFalse(self.calls or self.timers)

    def test_identity_must_still_match(self):
        self.magnet.return_value = None
        self.app.reconcile()
        self.assertFalse(self.calls)

    def test_authentication_failure_repairs_only_once(self):
        self.device.update(Paired=True, Bonded=True)
        self.app.reconcile()
        self.change(Connected=True)
        reason = Mock(unpack=lambda: ('org.bluez.Reason.Authentication', ''))
        self.app.disconnected(None, None, self.pen, None, None, reason)
        self.change(Connected=False)
        self.reply('Connect', False)
        self.reply('RemoveDevice', False)
        self.snapshot()
        self.app.disconnected(None, None, self.pen, None, None, reason)
        self.reply('Connect', False)
        self.assertFalse(self.calls)
        self.assertEqual(len(self.timers), 1)

    def test_authentication_signal_cancels_scheduled_retry(self):
        self.device.update(Paired=True, Bonded=True)
        self.app.reconcile()
        self.reply('Connect', False)
        reason = Mock(unpack=lambda: ('org.bluez.Reason.Authentication', ''))
        self.app.disconnected(None, None, self.pen, None, None, reason)
        self.assertFalse(self.timers)
        self.reply('RemoveDevice')
        del self.app.objects[self.pen]
        self.snapshot()
        self.reply('SetDiscoveryFilter')
        self.reply('StartDiscovery')

    def test_hid_recovery_waits_for_pair_reply(self):
        self.change(Connected=True)
        with patch.object(radio, 'hid_has_empty_id', return_value=True):
            self.change(Paired=True, Bonded=True, ServicesResolved=True,
                        Modalias='bluetooth:v0022p4D80d0001')
            self.reply('Pair')
            self.change(Connected=False, ServicesResolved=False)
            self.reply('Disconnect')
            self.reply('GetManagedObjects', True, Mock(unpack=lambda: (self.app.objects,)))
            self.change(Connected=True, ServicesResolved=True)
            self.reply('Connect')
            self.assertFalse(self.calls or self.timers)


if __name__ == '__main__':
    unittest.main()
