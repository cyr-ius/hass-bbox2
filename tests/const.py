from pytest_homeassistant_custom_component.common import load_json_object_fixture

INFO = [load_json_object_fixture("info.json")]
MEM = [load_json_object_fixture("memory.json")]
CPU = [load_json_object_fixture("cpu.json")]
LEDS = [load_json_object_fixture("leds.json")]
DEVICES = [load_json_object_fixture("devices.json")]
WAN_IP_STATS = [load_json_object_fixture("wan_ip_stats.json")]
PARENTALCONTROL = [load_json_object_fixture("parentalcontrol.json")]
WPS = [load_json_object_fixture("wps.json")]
WIFI = [load_json_object_fixture("wifi.json")]
WAN_IP = [load_json_object_fixture("wan_ip.json")]
SPEEDTEST_INFOS = [load_json_object_fixture("speedtest.json")]
LAN_STATS = [
    {
        "lan": {
            "stats": {
                "port": [
                    {"index": 1, "rx": {"bandwidth": 100}, "tx": {"bandwidth": 10}},
                    {"index": 2, "rx": {"bandwidth": 50.5}, "tx": {"bandwidth": None}},
                ]
            }
        }
    }
]
SERVICES = [
    {
        "services": {
            "firewall": {"enable": 1},
            "dyndns": {"state": 2},
            "upnp": {"igd": {"enable": 0}},
            "gamermode": {"enable": 0},
            "nat": {"nbrules": 3},
        }
    }
]
WAN_DIAGS = [
    {
        "diags": {
            "ping": [
                {"status": "OK", "average": 4000},
                {"status": "OK", "average": 6000},
                {"status": "Error", "average": 90000},
            ],
            "dns": [{"status": "Error", "average": 0}],
        }
    }
]
VOIP = [
    {
        "voip": [
            {
                "id": 1,
                "status": "Up",
                "callstate": "Idle",
                "uri": "0100000000",
                "message_count": 2,
                "notanswered": 1,
            }
        ]
    }
]
SERIAL_NUMBER = INFO[0]["device"]["serialnumber"]

MOCK_USER_INPUT = {
    "host": "192.168.1.1",
    "password": "mock_password",
    "use_tls": False,
    "verify_ssl": False,
}
