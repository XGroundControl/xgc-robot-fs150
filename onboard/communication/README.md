# MAVLink routing

`xgc-mavlink-router` supplies the router executable. The FS150 configuration
uses UART `/dev/ttyS7` at 921600 baud and exposes three routes.

- TCP 5760 accepts ground connections.
- Remote UDP 14560 filters messages 105, 106, 331 and 132. Rate limits apply to this output only.
- Local UDP 14561 carries the full stream on loopback.

The diagnostic MAVROS unit uses `mavros/px4.launch` and an empty `gcs_url`.
The launcher checks the controller identity through the local router.
Keep forwarding on the router to avoid duplicate broadcasts.
