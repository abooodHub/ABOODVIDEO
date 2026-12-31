from app.services.io_counters import io_rates, parse_io_stat


def test_rates_use_deltas_and_reject_resets_or_device_changes():
    first = parse_io_stat("8:0 rbytes=100 wbytes=200 rios=4\n8:1 rbytes=50 wbytes=0")
    second = parse_io_stat("8:0 rbytes=300 wbytes=400\n8:1 rbytes=70 wbytes=20")
    assert io_rates(first, second, 2) == {"read_bytes_per_second": 110, "write_bytes_per_second": 110}
    assert io_rates(None, second, 2) is None
    assert io_rates(second, first, 2) is None
    assert io_rates(first, {"8:0": (300, 400)}, 2) is None
    assert parse_io_stat("8:0 rbytes=bad wbytes=1") is None
