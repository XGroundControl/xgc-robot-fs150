# Router configuration upgrades

The router package registers `router.conf` and `onboard.env` as dpkg conffiles.
A normal removal preserves them. Purging the package removes its configuration
and local router overrides.

Run `python3 .xgc2/scripts/test_configuration_upgrade.py ROUTER.deb` to check
the package metadata and isolated configuration fixtures. For actual upgrade
tests, use a disposable Focal container with the router dependency installed
and no existing FS150 configuration. Run
`python3 .xgc2/scripts/test_actual_configuration_upgrade.py OLD.deb NEW.deb`
inside the container. The test records service commands and checks both factory
and modified settings through reinstall, removal and purge.
