"""Tests for per-body native USB debugger compatibility registry and checks."""
from dataclasses import replace
import hashlib
from pathlib import Path
import struct
import unittest

from src.a6400.targets.usb_debugger_compat import (
    ILCE7M3_USB_EXTCMD_NORMALIZED_SHA256,
    ILCE7M3_USB_EXTCMD_SHA256,
    ILCE7M3_USB_EXTCMD_SIZE,
    ZVE10_LIBUSBCMD_SHA256,
    ZVE10_LIBUSBCMD_SIZE,
    find_debugger_target_by_model,
    get_debugger_target,
    list_debugger_targets,
    load_reference_usb_extcmd,
    verify_camera_debugger_compatibility,
)
from tools.research.elf_metadata_identity import normalize_elf_metadata


def _minimal_elf32_arm() -> bytes:
    """Smallest input ``normalize_elf_metadata`` accepts: ELF32 LE ARM, no sections.

    Lets a test drive the digest path without the proprietary camera pulls, which are
    not present on every host.
    """
    ident = b"\x7fELF\x01\x01\x01\x00" + b"\x00" * 8
    body = struct.pack(
        "<HHIIIIIHHHHHH",
        3, 40, 1, 0, 0, 0, 0, 52, 0, 0, 40, 0, 0,
    )
    return ident + body

ROOT = Path(__file__).resolve().parents[1]
ILCE_7C_PULL = ROOT / "artifacts/hardware/ilce-7c-2.00-pull"
ILCE_6400_UPDATER = (
    ROOT
    / "firmware/extracted_a6400/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked"
)


class TestUsbDebuggerCompat(unittest.TestCase):
    def test_registry_lists_qualified_targets(self):
        targets = list_debugger_targets()
        self.assertIn("ilce_6400", targets)
        self.assertIn("ilce_7c", targets)
        self.assertIn("zv_e10", targets)
        self.assertIn("ilce_7m3", targets)
        self.assertEqual(get_debugger_target("ILCE-7C").target_id, "ilce_7c")
        self.assertEqual(get_debugger_target("ZV-E10").target_id, "zv_e10")
        self.assertEqual(get_debugger_target("zve10").target_id, "zv_e10")

    def test_unknown_target_raises(self):
        with self.assertRaises(KeyError):
            get_debugger_target("ilce_9999")

    @unittest.skipUnless(
        (ILCE_7C_PULL / "usb_extcmd.ko").is_file()
        and (ILCE_7C_PULL / "libusbcmd.so").is_file(),
        "ILCE-7C 2.00 pull fixtures not present",
    )
    def test_ilce_7c_live_pull_is_compatible_and_rejects_mutations(self):
        spec = get_debugger_target("ilce_7c")
        actual_ko = (ILCE_7C_PULL / "usb_extcmd.ko").read_bytes()
        actual_lib = (ILCE_7C_PULL / "libusbcmd.so").read_bytes()
        _, ref_ko = load_reference_usb_extcmd(spec, ROOT)

        ok = verify_camera_debugger_compatibility(spec, actual_ko, actual_lib, ref_ko)
        self.assertTrue(ok["compatible"], ok)
        self.assertTrue(ok["libusbcmd_match"])
        self.assertTrue(ok["usb_extcmd_match"])
        self.assertTrue(ok["exact_usb_extcmd_match"])
        self.assertIsNone(ok["reason"])

        # Also works without a local reference file (e.g. fresh clone without proprietary pulls)
        ok_no_ref = verify_camera_debugger_compatibility(spec, actual_ko, actual_lib, None)
        self.assertTrue(ok_no_ref["compatible"], ok_no_ref)

        # Mutate a libusbcmd.so byte -> must fail
        bad_lib = bytearray(actual_lib)
        bad_lib[0] ^= 0xFF
        fail_lib = verify_camera_debugger_compatibility(spec, actual_ko, bytes(bad_lib), ref_ko)
        self.assertFalse(fail_lib["compatible"])
        self.assertFalse(fail_lib["libusbcmd_match"])
        self.assertIn("libusbcmd.so mismatch", fail_lib["reason"])

        # Mutate a code/header byte in usb_extcmd.ko -> must fail
        bad_ko = bytearray(actual_ko)
        bad_ko[100] ^= 0xFF
        fail_ko = verify_camera_debugger_compatibility(spec, bytes(bad_ko), actual_lib, ref_ko)
        self.assertFalse(fail_ko["compatible"])
        self.assertFalse(fail_ko["usb_extcmd_match"])
        self.assertIn("usb_extcmd.ko mismatch", fail_ko["reason"])

    def test_accepted_libusbcmd_variants_scoped_per_target(self):
        self.assertEqual(
            len(get_debugger_target("ilce_6400").accepted_libusbcmd_variants()),
            2,
        )
        self.assertEqual(
            len(get_debugger_target("ilce_7c").accepted_libusbcmd_variants()),
            1,
        )
        self.assertEqual(
            len(get_debugger_target("ilce_6400a").accepted_libusbcmd_variants()),
            1,
        )
        self.assertEqual(
            len(get_debugger_target("ilce_7m3").accepted_libusbcmd_variants()),
            1,
        )

    @unittest.skipUnless(
        (ILCE_6400_UPDATER / "kmod/usb_extcmd.ko").is_file()
        and (ILCE_6400_UPDATER / "lib/libusbcmd.so").is_file(),
        "Extracted ILCE-6400 FW 2.00 updater image fixtures not present",
    )
    def test_ilce_6400_accepts_official_fw200_updater_libusbcmd_and_rejects_mutations(self):
        spec = get_debugger_target("ilce_6400")
        actual_ko = (ILCE_6400_UPDATER / "kmod/usb_extcmd.ko").read_bytes()
        actual_lib = (ILCE_6400_UPDATER / "lib/libusbcmd.so").read_bytes()
        _, ref_ko = load_reference_usb_extcmd(spec, ROOT)

        ok = verify_camera_debugger_compatibility(spec, actual_ko, actual_lib, ref_ko)
        self.assertTrue(ok["compatible"], ok)
        self.assertTrue(ok["libusbcmd_match"])
        self.assertTrue(ok["usb_extcmd_match"])
        self.assertTrue(ok["exact_usb_extcmd_match"])
        self.assertIsNone(ok["reason"])

        ok_no_ref = verify_camera_debugger_compatibility(spec, actual_ko, actual_lib, None)
        self.assertTrue(ok_no_ref["compatible"], ok_no_ref)

        bad_lib = bytearray(actual_lib)
        bad_lib[0] ^= 0xFF
        fail_lib = verify_camera_debugger_compatibility(spec, actual_ko, bytes(bad_lib), ref_ko)
        self.assertFalse(fail_lib["compatible"])
        self.assertFalse(fail_lib["libusbcmd_match"])
        self.assertIn("libusbcmd.so mismatch", fail_lib["reason"])

        a6400a_spec = get_debugger_target("ilce_6400a")
        fail_a6400a = verify_camera_debugger_compatibility(a6400a_spec, actual_ko, actual_lib, None)
        self.assertFalse(fail_a6400a["compatible"])
        self.assertFalse(fail_a6400a["libusbcmd_match"])

    def test_ilce_7m3_is_registered_with_its_own_pinned_driver_pair(self):
        """E0757: the live a7 III driver pair is pinned to this body, not to a baseline.

        The normalized ``usb_extcmd.ko`` digest matches neither verified baseline, so the
        entry pins the body's own capture and carries no reference file — a match here
        means "this is the same body we captured", never "this body is ABI-equivalent to
        an ILCE-6400".
        """
        spec = get_debugger_target("ilce_7m3")
        self.assertEqual(spec.model_name, "ILCE-7M3")
        self.assertEqual(spec.qualification, "reference")
        self.assertEqual(spec.bootstrap_mode, "senser_ff01")
        self.assertEqual(spec.usb_extcmd_reference_paths, ())
        self.assertEqual(spec.usb_extcmd_size, ILCE7M3_USB_EXTCMD_SIZE)
        self.assertEqual(
            spec.usb_extcmd_normalized_sha256, ILCE7M3_USB_EXTCMD_NORMALIZED_SHA256
        )
        self.assertEqual(spec.usb_extcmd_exact_sha256s, (ILCE7M3_USB_EXTCMD_SHA256,))
        self.assertEqual(
            (spec.libusbcmd_size, spec.libusbcmd_sha256),
            (ZVE10_LIBUSBCMD_SIZE, ZVE10_LIBUSBCMD_SHA256),
        )
        self.assertEqual(
            find_debugger_target_by_model("ILCE-7M3", "4.03").target_id, "ilce_7m3"
        )
        # The resolver falls back to the only entry for a model when the firmware string is
        # not listed, so a 4.04 body still resolves here and is then judged against the 4.03
        # pin.  Harmless while every write path is gated by debugger_payload_qualified, and
        # recorded as a known limit rather than hidden: tightening the resolver would change
        # the state reported for other bodies and belongs with the fail-open work.
        self.assertEqual(
            find_debugger_target_by_model("ILCE-7M3", "4.04").target_id, "ilce_7m3"
        )

    def test_debugger_payload_gate_refuses_even_when_both_digests_match(self):
        """A driver-pair match is not a licence to write: the payload flag decides.

        Built from synthetic bytes with the spec re-pinned to them, because the real a7 III
        binaries are proprietary captures that stay out of the repository.
        """
        spec = get_debugger_target("ilce_7m3")
        self.assertFalse(spec.debugger_payload_qualified)

        fake_ko = _minimal_elf32_arm()
        fake_lib = b"libusbcmd-fixture" * 4
        pinned = replace(
            spec,
            usb_extcmd_size=len(fake_ko),
            usb_extcmd_normalized_sha256=str(normalize_elf_metadata(fake_ko)["normalized_sha256"]),
            libusbcmd_size=len(fake_lib),
            libusbcmd_sha256=hashlib.sha256(fake_lib).hexdigest(),
        )

        verdict = verify_camera_debugger_compatibility(pinned, fake_ko, fake_lib, None)
        self.assertTrue(verdict["libusbcmd_match"], verdict)
        self.assertTrue(verdict["usb_extcmd_match"], verdict)
        self.assertFalse(verdict["debugger_payload_qualified"])
        self.assertFalse(verdict["compatible"])
        self.assertIn("no debugger payload build is qualified", str(verdict["reason"]))

        # The same bytes pass once a body earns a payload build, so the gate is the only
        # thing refusing — it is not a digest mismatch in disguise.
        qualified = replace(pinned, debugger_payload_qualified=True)
        passing = verify_camera_debugger_compatibility(qualified, fake_ko, fake_lib, None)
        self.assertTrue(passing["compatible"], passing)
        self.assertIsNone(passing["reason"])


if __name__ == "__main__":
    unittest.main()
