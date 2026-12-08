"""Constants of the Elausys AJAX gateway integration."""

DOMAIN = "elausys_ajax"
MANUFACTURER = "Elausys"
MODEL = "AJAX-MBTCP"
GATEWAY_NAME = "AJAX Alarm Gateway"  # name of the gateway device: the address is not part of it

# config entry data: how to reach the gateway
CONF_UNIT = "unit"

# config entry options: what becomes entities
CONF_MODE = "mode"
CONF_AREAS = "areas"
CONF_ZONES = "zones"  # {"<zone number>": <ZONE_CLASSES entry>}
CONF_PGS = "pgs"  # PG channels that become switches
CONF_CAMERAS = "cameras"  # PG channels that follow a camera event: binary sensors, not switches
CONF_VIS = "vis"

MODE_SINGLE = "single"  # one alarm panel, global commands, state of area 1
MODE_PARTITIONS = "partitions"  # one panel per selected area, plus the whole system

ZONE_CLASSES = ["motion", "door", "window", "smoke", "other"]
DEFAULT_ZONE_CLASS = "motion"

ISSUE_WRITE_DISABLED = "write_disabled"
