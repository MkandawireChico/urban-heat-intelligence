import hashlib
from pathlib import Path

from scripts.acquire_worldpop_2024 import EXPECTED_SHA256, FILENAME, sha256_file


def test_expected_asset_identity_is_explicit():
    assert FILENAME == "mwi_pop_2024_CN_100m_R2025A_v1.tif"
    assert len(EXPECTED_SHA256) == 64
    assert EXPECTED_SHA256 == EXPECTED_SHA256.lower()


def test_sha256_file_matches_standard_digest(tmp_path: Path):
    target = tmp_path / "sample.bin"
    target.write_bytes(b"blantyre-worldpop-check")
    assert sha256_file(target) == hashlib.sha256(b"blantyre-worldpop-check").hexdigest()
