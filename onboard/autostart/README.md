# FS150 services

The router package installs the communication unit. The full profile installs
MAVROS and Media Edge units. Installation leaves all units inactive on a new
system. The robot adapter manages VRPN and vision pose.

The UART check reads device metadata only. An unknown UART controller returns
77 to a manual caller. In managed mode the launcher logs the reason and exits
without starting the router. Restart it explicitly after the controller is
available. Device timeouts and router failures follow the service restart policy.
The UART check does not establish a flight controller connection.
