from app.services.system_telemetry import parse_io_pressure


def test_io_pressure_reads_full_and_some():
    result = parse_io_pressure(
        "some avg10=12.50 avg60=8.20 avg300=1.00 total=123\n"
        "full avg10=4.00 avg60=2.50 avg300=0.20 total=45\n"
    )
    assert result["some"]["avg10"] == 12.5
    assert result["full"]["avg60"] == 2.5


def test_io_pressure_missing_or_invalid_is_unknown():
    assert parse_io_pressure("") is None
    assert parse_io_pressure("full avg10=nan avg60=4 avg300=1") is None
    assert parse_io_pressure("some avg10=101 avg60=0 avg300=0") is None
    assert parse_io_pressure("full avg10=1") is None
