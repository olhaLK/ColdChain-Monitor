import copy

import pytest

from modules import compression


TEST_DATA = (
    b"ColdChain Monitor IoT sensor data "
    * 1000
)


@pytest.mark.parametrize(
    "algorithm",
    ["gzip", "zlib", "bzip2"]
)
def test_lossless_compression(algorithm):
    """Перевірка стиснення без втрат."""

    methods = compression.ALGORITHMS[algorithm]

    compressed = methods["compress"](TEST_DATA)

    restored = methods["decompress"](compressed)

    assert restored == TEST_DATA


@pytest.mark.parametrize(
    "algorithm",
    ["gzip", "zlib", "bzip2"]
)
def test_compression_efficiency(algorithm):
    """Перевірка зменшення обсягу даних."""

    methods = compression.ALGORITHMS[algorithm]

    compressed = methods["compress"](TEST_DATA)

    assert len(compressed) < len(TEST_DATA)


def test_cloud_package(tmp_path, monkeypatch):
    """Перевірка формування та відновлення пакета."""

    monkeypatch.setattr(
        compression,
        "COMPRESSION_DIR",
        tmp_path
    )

    data = (
        b'{"system":"ColdChain Monitor",'
        b'"record_count":0,"records":[]}'
    )

    package = compression.create_cloud_package(
        data,
        "bzip2"
    )

    restored = compression.restore_cloud_package(
        package
    )

    assert restored["system"] == "ColdChain Monitor"

    assert restored["record_count"] == 0


def test_checksum_validation(tmp_path, monkeypatch):
    """Перевірка виявлення порушення цілісності."""

    monkeypatch.setattr(
        compression,
        "COMPRESSION_DIR",
        tmp_path
    )

    data = b'{"record_count":0,"records":[]}'

    package = compression.create_cloud_package(
        data,
        "bzip2"
    )

    damaged_package = copy.deepcopy(package)

    damaged_package["sha256"] = "0" * 64

    with pytest.raises(ValueError):

        compression.restore_cloud_package(
            damaged_package
        )
