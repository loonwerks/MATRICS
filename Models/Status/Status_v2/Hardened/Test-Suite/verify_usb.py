"""Check stored HMD logs in a FAT32 image or mounted USB directory.

The QEMU reader opens usb.img read-only. A plugged-in USB is read through its
mounted directory. No storage decryption key is needed. Content checks can
detect missing, incomplete, or obvious plaintext records; only decryption
could prove authenticity.
"""

import csv
import json
import math
import struct
import time
from collections import Counter
from pathlib import Path
from typing import Optional

from progress import show_progress


USB_IMG = (
    Path(__file__).resolve().parent.parent
    / "Ground-Station/components"
    / "cpuSw_dataManager_dataStorage_dataStorage/board/qemu_virt_aarch64/usb.img"
)
# Layout of one stored EncryptedLogMessage_Impl:
# 0..11 nonce | 12..4075 ciphertext and zero padding | 4076..4091 tag
# 4092..4095 little-endian ciphertext length
STORED_LOG_SIZE = 4096
MAX_CIPHERTEXT_SIZE = 4064
NONCE_SIZE = 12
TAG_OFFSET = 4076
LENGTH_OFFSET = 4092


def expected_files(csv_path: Path) -> dict[str, bytes]:
    """Map each sent JSON message to the filename storage should create."""
    expected = {}
    with csv_path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            message = row["message"].encode("utf-8")
            log = json.loads(message)
            name = f"g{log['guardID']}_d{log['deviceID']}_t{log['timestamp']}.hmdlog"
            expected[name] = message
    return expected


def read_image_files(image_path: Path, wanted: Optional[set[str]] = None) -> dict[str, bytes]:
    """Read requested files, or every regular file, from the FAT32 root."""
    with image_path.open("rb") as image:
        # FAT32 geometry lives in the first 512-byte sector (the boot sector).
        boot = image.read(512)
        if len(boot) != 512 or boot[510:512] != b"\x55\xaa" or boot[82:90] != b"FAT32   ":
            raise ValueError(f"{image_path} is not a FAT32 image")
        sector_size = struct.unpack_from("<H", boot, 11)[0]
        sectors_per_cluster = boot[13]
        reserved_sectors = struct.unpack_from("<H", boot, 14)[0]
        fat_count = boot[16]
        fat_sectors = struct.unpack_from("<I", boot, 36)[0]
        root_cluster = struct.unpack_from("<I", boot, 44)[0]
        if sector_size not in (512, 1024, 2048, 4096) or not sectors_per_cluster:
            raise ValueError("invalid FAT32 geometry")
        cluster_size = sector_size * sectors_per_cluster
        data_start = (reserved_sectors + fat_count * fat_sectors) * sector_size

        def cluster_chain(first_cluster):
            """Follow FAT entries from a first cluster to the end marker."""
            seen = set()
            cluster = first_cluster
            while 2 <= cluster < 0x0FFFFFF8:
                if cluster in seen:
                    raise ValueError("FAT32 cluster chain contains a loop")
                seen.add(cluster)
                yield cluster
                image.seek(reserved_sectors * sector_size + cluster * 4)
                entry = image.read(4)
                if len(entry) != 4:
                    raise ValueError("truncated FAT32 allocation table")
                cluster = struct.unpack("<I", entry)[0] & 0x0FFFFFFF
            if cluster < 0x0FFFFFF8:
                raise ValueError("incomplete FAT32 cluster chain")

        def cluster_bytes(cluster):
            """Read one data cluster from the image."""
            image.seek(data_start + (cluster - 2) * cluster_size)
            data = image.read(cluster_size)
            if len(data) != cluster_size:
                raise ValueError("truncated FAT32 cluster")
            return data

        def file_bytes(first_cluster, size):
            """Join a file's clusters and trim to the directory entry's size."""
            if size == 0:
                return b""
            content = bytearray()
            for cluster in cluster_chain(first_cluster):
                content.extend(cluster_bytes(cluster))
                if len(content) >= size:
                    return bytes(content[:size])
            raise ValueError("file shorter than its directory entry")

        found = {}
        long_name_parts = {}
        for cluster in cluster_chain(root_cluster):
            directory = cluster_bytes(cluster)
            for offset in range(0, cluster_size, 32):
                entry = directory[offset:offset + 32]
                if entry[0] == 0:
                    return found
                if entry[0] == 0xE5:
                    long_name_parts.clear()
                    continue
                attributes = entry[11]
                if attributes == 0x0F:
                    # FAT stores long filename pieces before their short entry,
                    # in reverse order. Their sequence numbers restore the name.
                    offsets = (1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30)
                    chars = [struct.unpack_from("<H", entry, pos)[0] for pos in offsets]
                    long_name_parts[entry[0] & 0x1F] = "".join(
                        chr(char) for char in chars if char not in (0, 0xFFFF)
                    )
                    continue
                name = "".join(long_name_parts[index] for index in sorted(long_name_parts))
                long_name_parts.clear()
                if not name:
                    short_name = entry[:8].decode("ascii", errors="replace").rstrip()
                    extension = entry[8:11].decode("ascii", errors="replace").rstrip()
                    name = f"{short_name}.{extension}" if extension else short_name
                if attributes & 0x10:
                    if wanted is None:
                        raise ValueError(f"{name}: subdirectory contents cannot be checked")
                    continue
                # Volume labels have no file content to check.
                if attributes & 0x08 or (wanted is not None and name not in wanted):
                    continue
                first_cluster = (
                    (struct.unpack_from("<H", entry, 20)[0] << 16)
                    | struct.unpack_from("<H", entry, 26)[0]
                )
                size = struct.unpack_from("<I", entry, 28)[0]
                found[name] = file_bytes(first_cluster, size)
                if wanted is not None and len(found) == len(wanted):
                    return found
        return found


def read_usb_files(source: Path, wanted: Optional[set[str]] = None) -> dict[str, bytes]:
    """Read files from the root of a mounted USB directory."""
    if not source.is_dir() or not source.is_mount():
        raise ValueError(f"{source} is not a mounted USB directory")
    if wanted is None:
        paths = [path for path in source.iterdir()
                 if path.is_file() and path.suffix.lower() == ".hmdlog"]
    else:
        paths = [source / name for name in wanted if (source / name).is_file()]
    return {path.name: path.read_bytes() for path in paths}


def check_encrypted_file(name: str, data: bytes, plaintext: bytes = b"") -> None:
    """Check record shape and reject recognizable plaintext without a key."""
    # Old guest images wrote four zero bytes after the 4096-byte log frame.
    if len(data) == 4100 and data[4096:] == b"\x00" * 4:
        data = data[:4096]
    if len(data) != STORED_LOG_SIZE:
        raise ValueError(f"{name}: expected {STORED_LOG_SIZE} bytes, found {len(data)}")
    length = struct.unpack_from("<I", data, LENGTH_OFFSET)[0]
    if not 0 < length <= MAX_CIPHERTEXT_SIZE:
        raise ValueError(f"{name}: invalid ciphertext length {length}")
    nonce = data[:NONCE_SIZE]
    ciphertext = data[NONCE_SIZE:NONCE_SIZE + length]
    tag = data[TAG_OFFSET:LENGTH_OFFSET]
    padding = data[NONCE_SIZE + length:TAG_OFFSET]
    if not any(nonce) or not any(tag) or any(padding):
        raise ValueError(f"{name}: invalid nonce, tag, or ciphertext padding")
    if (plaintext and plaintext in data) or b"hmdPosition" in ciphertext or b"targetCount" in ciphertext:
        raise ValueError(f"{name}: recognizable plaintext in stored content")
    counts = Counter(ciphertext)
    # Random-looking bytes are evidence of encryption, not cryptographic proof.
    entropy = -sum((n / length) * math.log2(n / length) for n in counts.values())
    if entropy < 6.5:
        raise ValueError(f"{name}: ciphertext does not look encrypted (entropy {entropy:.2f})")


def wait_for_usb_visibility(seconds: float) -> None:
    """Allow filesystem changes to become readable to the test suite."""
    if not seconds:
        return
    print("\nWaiting for the filesystem to make USB image updates readable to the test suite...")
    wait_start = time.monotonic()
    while True:
        elapsed = min(seconds, time.monotonic() - wait_start)
        show_progress("USB read", elapsed, seconds, "filesystem visibility")
        if elapsed >= seconds:
            return
        time.sleep(min(1, seconds - elapsed))


def verify_usb_image(csv_path: Path, timeout_seconds: float = 120,
                     visibility_wait_seconds: float = 0,
                     usb_mount: Optional[Path] = None) -> int:
    """Check expected files in the QEMU image or a mounted USB directory."""
    expected = expected_files(csv_path)
    wait_for_usb_visibility(visibility_wait_seconds)
    deadline = time.monotonic() + timeout_seconds
    source_name = "usb.img" if usb_mount is None else str(usb_mount)
    valid = 0
    while True:
        try:
            found = (read_image_files(USB_IMG, set(expected)) if usb_mount is None
                     else read_usb_files(usb_mount, set(expected)))
            missing = set(expected) - set(found)
            invalid = []
            for name, data in found.items():
                try:
                    check_encrypted_file(name, data, expected[name])
                except ValueError as error:
                    invalid.append(str(error))
            valid = len(found) - len(invalid)
            if not missing and not invalid:
                show_progress("USB", valid, len(expected), "encrypted files verified")
                return len(found)
            problem = invalid[0] if invalid else f"{len(missing)} files not yet visible"
            detail = f"{len(missing)} missing, {len(invalid)} incomplete"
        except ValueError as error:
            problem = str(error)
            detail = "reading FAT32 image" if usb_mount is None else "reading mounted USB"
        show_progress("USB", valid, len(expected), detail)
        now = time.monotonic()
        if now >= deadline:
            raise ValueError(f"{source_name} verification failed: {problem}")
        time.sleep(1)


def verify_all_usb_files_encrypted(timeout_seconds: float = 120,
                                   visibility_wait_seconds: float = 60,
                                   usb_mount: Optional[Path] = None) -> int:
    """Accept empty files and check nonempty files for encrypted log layout."""
    wait_for_usb_visibility(visibility_wait_seconds)

    deadline = time.monotonic() + timeout_seconds
    source_name = "usb.img" if usb_mount is None else str(usb_mount)
    checked = 0
    total = 1
    while True:
        try:
            found = (read_image_files(USB_IMG) if usb_mount is None
                     else read_usb_files(usb_mount))
            if not found:
                if usb_mount is None:
                    raise ValueError("no regular files found in usb.img")
                raise ValueError(f"no HMD log files found in {source_name}")
            total = len(found)
            checked = 0
            show_progress("USB", checked, total, "checking stored files")
            for name, data in found.items():
                if data:
                    check_encrypted_file(name, data)
                checked += 1
                show_progress("USB", checked, total, "stored files checked")
            return total
        except ValueError as error:
            problem = str(error)
        show_progress("USB", checked, total, "checking stored files")
        if time.monotonic() >= deadline:
            raise ValueError(f"{source_name} encryption check failed: {problem}")
        time.sleep(1)


def verify_usb_zeroized(timeout_seconds: float = 120) -> int:
    """Wait until every byte of the USB image is zero; return its size."""
    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            with USB_IMG.open("rb") as image:
                size = 0
                zeroized = True
                while chunk := image.read(1024 * 1024):
                    size += len(chunk)
                    if chunk.count(0) != len(chunk):
                        zeroized = False
                        break
            if size and zeroized:
                show_progress("USB", 1, 1, "image zeroized")
                return USB_IMG.stat().st_size
            problem = "USB image still contains nonzero bytes"
        except OSError as error:
            problem = str(error)
        show_progress("USB", 0, 1, "waiting for zeroization")
        if time.monotonic() >= deadline:
            raise ValueError(f"usb.img zeroization failed: {problem}")
        time.sleep(1)
