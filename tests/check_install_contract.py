#!/usr/bin/env python3
"""Execute the install hook and launchers against isolated service boundaries."""
from pathlib import Path
import os
import subprocess
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
AUTOSTART = ROOT / 'onboard/autostart/src/fs150_onboard_autostart'
with tempfile.TemporaryDirectory() as directory:
    work = Path(directory)
    binary = work / 'bin'
    binary.mkdir()
    log = work / 'calls'
    for name in ('systemctl', 'roslaunch', 'rospack'):
        p = binary / name
        p.write_text('#!/bin/sh\nprintf "%s %s\\n" "'+name+'" "$*" >> "$CALLS"\n')
        p.chmod(0o755)
    env = dict(os.environ, PATH=str(binary)+':'+os.environ['PATH'], CALLS=str(log))
    hook = work / 'postinst'
    hook.write_text((ROOT / '.xgc2/debian/xgc2-fs150-mavlink-router/postinst').read_text().replace('/etc/apt/preferences.d', str(work / 'preferences')))
    subprocess.run(['sh', str(hook), 'configure'], env=env, check=True)
    assert log.read_text().splitlines() == ['systemctl daemon-reload']
    postrm = ROOT / '.xgc2/debian/xgc2-fs150-mavlink-router/postrm'
    for action in ('upgrade', 'failed-upgrade', 'abort-upgrade', 'disappear', 'remove'):
        log.write_text('')
        subprocess.run(['sh', str(postrm), action], env=env, check=True)
        expected = ['systemctl daemon-reload']
        if action == 'remove':
            expected.extend([
                'systemctl reset-failed xgc2-fs150-mavlink-router.service',
            ])
        assert log.read_text().splitlines() == expected, action
    # Simulate a running service manager. No sibling unit belongs to the router.
    prerm = work / 'prerm'
    prerm.write_text((postrm.parent / 'prerm').read_text().replace('/run/systemd/system', str(work)))
    for action in ('upgrade', 'remove', 'deconfigure'):
        log.write_text('')
        subprocess.run(['sh', str(prerm), action], env=env, check=True)
        expected = [] if action == 'upgrade' else ['systemctl stop xgc2-fs150-mavlink-router.service']
        assert log.read_text().splitlines() == expected
    settings = (AUTOSTART / 'config/onboard.env').read_text()
    assert 'MAV_SYS_ID' not in settings and 'MOCAP_RIGID_BODY' not in settings
    assert 'UART_DEVICE=/dev/ttyS7' in settings
print('PASS router installation preserves services and has no aircraft identity settings')

# Check the entire declared runtime dependency set. This catches obsolete extras
# without making a negative grep look like a package installation to release audit.
package_script = (ROOT / '.xgc2/scripts/package_deb.sh').read_text()
profile_dependencies = next(line.partition(':')[2].strip() for line in package_script.splitlines() if line.startswith('Depends:'))
actual = {part.strip().split()[0] for part in profile_dependencies.split(',')}
expected = {'python3', 'ros-noetic-ros-base', 'ros-noetic-mavros',
            'ros-noetic-mavros-extras', 'ros-noetic-vrpn-client-ros', 'xgc-mavlink-router', '${PROCESS_DEF_PACKAGE}'}
assert actual == expected, (actual, expected)
metadata = (ROOT / '.xgc2/product.yml').read_text()
assert '  - chrony\n' not in metadata, 'Clock provider selection belongs to the host baseline'
print('PASS exact FS150 runtime dependency set')
