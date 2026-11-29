"""Tests for one-click USB debugger setup and onboarding bundle tooling."""
from contextlib import nullcontext
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock
import zipfile

from src.a6400.targets.usb_debugger_compat import (
    PAYLOAD_ASSETS,
    find_debugger_target_by_model,
    get_debugger_target,
)
from tools.research.onboard_debugger_bundle import inspect_and_unpack_bundle
from tools.setup_usb_debugger import (
    ONBOARDING_PROC_FILES,
    build_onboarding_bundle,
    detect_msc_camera,
    ensure_payload_binaries,
)

ROOT = Path(__file__).resolve().parents[1]
ILCE_7C_PULL = ROOT / "artifacts/hardware/ilce-7c-2.00-pull"


def _minimal_elf32_arm() -> bytes:
    """The smallest input ``normalize_elf_metadata`` accepts: ELF32 LE ARM, no sections.

    Used where a test exercises the bundle's proc capture, not ELF identity; the
    proprietary camera fixtures are not present on every host.
    """
    ident = b"\x7fELF\x01\x01\x01\x00" + b"\x00" * 8
    body = struct.pack(
        "<HHIIIIIHHHHHH",
        3, 40, 1,  # e_type = ET_DYN, e_machine = EM_ARM, e_version
        0,  # e_entry
        0,  # e_phoff
        0,  # e_shoff
        0,  # e_flags
        52,  # e_ehsize
        0,  # e_phentsize
        0,  # e_phnum
        40,  # e_shentsize
        0,  # e_shnum
        0,  # e_shstrndx
    )
    return ident + body


MINIMAL_ELF32_ARM = _minimal_elf32_arm()


class _FakeSenserCam:
    def __init__(self, files: dict[str, bytes]):
        self.files = dict(files)
        self.writes: list[tuple[str, bytes]] = []

    def readFile(self, path: str) -> bytes:
        if path not in self.files:
            raise RuntimeError("Senser file control error 130")
        return self.files[path]

    def writeFile(self, path: str, data: bytes) -> None:
        self.writes.append((path, data))
        self.files[path] = data


class TestSetupUsbDebugger(unittest.TestCase):
    def test_windows_mass_storage_survives_libusb_open_failure(self):
        device_type = type("SonyExtCmdDevice", (), {})
        native_camera = device_type()
        import_driver = mock.Mock(side_effect=nullcontext)

        def list_devices(driver, quiet=False):
            yield native_camera
            if driver is None:
                raise NotImplementedError("Operation not supported or unimplemented on this platform")

        camera = mock.Mock()
        camera.getCameraInfo.return_value = SimpleNamespace(modelName="ILCE-7M3", modelCode="12345")
        updater = mock.Mock()
        updater.getFirmwareVersion.return_value = ("4.04", "0.00")
        modules = {
            "pmca.commands.usb": SimpleNamespace(importDriver=import_driver, listDevices=list_devices),
            "pmca.usb.sony": SimpleNamespace(
                SonyExtCmdDevice=device_type, SonyExtCmdCamera=lambda _: camera,
                SonyUpdaterCamera=lambda _: updater,
            ),
        }
        with mock.patch.dict("sys.modules", modules), mock.patch("tools.camera_debugger.sys.platform", "win32"):
            identity = detect_msc_camera()

        self.assertEqual(identity, {"model_name": "ILCE-7M3", "model_code": "12345", "firmware_version": "4.04"})
        self.assertEqual(import_driver.call_args_list, [mock.call(None), mock.call("native")])
        camera.getCameraInfo.assert_called_once_with()
        updater.getFirmwareVersion.assert_called_once_with()

    def test_find_debugger_target_by_model(self):
        self.assertEqual(find_debugger_target_by_model("ilce-7c", "2.00").target_id, "ilce_7c")
        self.assertEqual(find_debugger_target_by_model("ILCE-6400", "2.00").target_id, "ilce_6400")
        self.assertIsNone(find_debugger_target_by_model("ILCE-9M2", "2.00"))

    def test_ensure_payload_binaries_downloads_and_verifies_sha256(self):
        spec = get_debugger_target("ilce_7c")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            fake_files: dict[str, bytes] = {}
            for rel, meta in PAYLOAD_ASSETS.items():
                src = ROOT / rel
                if not src.is_file():
                    self.skipTest(f"Prebuilt payload missing locally: {rel}")
                fake_files[str(meta["url"])] = src.read_bytes()

            resolved = ensure_payload_binaries(
                spec,
                root=tmp_root,
                fetcher=lambda url: fake_files[url],
            )
            self.assertTrue(resolved[spec.payload_daemon].is_file())
            self.assertTrue(resolved[spec.payload_launcher].is_file())

            # Corrupt one payload -> must raise RuntimeError
            resolved[spec.payload_daemon].write_bytes(b"corrupted")
            with self.assertRaises(RuntimeError):
                ensure_payload_binaries(spec, root=tmp_root, fetcher=lambda url: fake_files[url])

    @unittest.skipUnless(
        (ILCE_7C_PULL / "usb_extcmd.ko").is_file()
        and (ILCE_7C_PULL / "libusbcmd.so").is_file(),
        "ILCE-7C 2.00 pull fixtures not present",
    )
    def test_onboarding_bundle_and_developer_unpack(self):
        actual_ko = (ILCE_7C_PULL / "usb_extcmd.ko").read_bytes()
        actual_lib = (ILCE_7C_PULL / "libusbcmd.so").read_bytes()
        cam = _FakeSenserCam(
            {
                "/lib/libc.so.6": b"FAKE_LIBC",
                "/proc/version": b"Linux (none) 3.0.27_nl-rt106+\n",
                "/proc/cpuinfo": b"Processor : ARMv7 Processor\n",
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            zip_path = build_onboarding_bundle(
                cam,
                {"model_name": "ILCE-9999", "model_code": "0000000000", "firmware_version": "1.00"},
                actual_ko,
                actual_lib,
                b"",
                False,
                root=tmp_root,
            )
            self.assertEqual(cam.writes, [], "Onboarding must never write to the camera")
            self.assertTrue(zip_path.is_file())

            with zipfile.ZipFile(zip_path, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("camera_identity.json", names)
                self.assertIn("compatibility_report.json", names)
                self.assertIn("usb_extcmd.ko", names)
                self.assertIn("libusbcmd.so", names)
                self.assertIn("libc.so.6", names)
                self.assertIn("proc/version.txt", names)
                report = json.loads(zf.read("compatibility_report.json").decode("utf-8"))
                self.assertTrue(report["usb_extcmd"]["matches_verified_baseline_normalized"])
                self.assertTrue(report["libusbcmd"]["matches_verified_baseline"])

            unpacked = inspect_and_unpack_bundle(zip_path, root=tmp_root)
            self.assertTrue(unpacked["baseline_compatible"])
            self.assertIn('target_id="ilce_9999"', unpacked["spec_snippet"])

    @staticmethod
    def _bundle_identity(model_name: str = "ILCE-7M3") -> dict[str, str]:
        return {
            "model_name": model_name,
            "model_code": "0032829540",
            "firmware_version": "4.03",
        }

    def test_onboarding_bundle_carries_the_address_map_sources(self):
        """A new body's bundle must carry the files a kernel address map is built from.

        E0348's ILCE-6400 map and the uipc_queues fields in
        src/a6400/targets/bodies/_common.py came from live reads of
        /proc/kallsyms and /proc/osal/uipc; a bundle without them cannot
        qualify a body at all.
        """
        wanted = {
            "/proc/kallsyms": b"c0008000 t _stext\nc0008040 T memcpy\n",
            "/proc/osal/uipc": b"queue 0 1 2\n",
            "/proc/149/comm": b"im.elf\n",
            "/proc/149/maps": b"00400000-00401000 r-xp 00000000 01:00 1 /usr/sbin/im.elf\n",
        }
        files = {"/lib/libc.so.6": b"FAKE_LIBC", **wanted}
        cam = _FakeSenserCam(files)
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = build_onboarding_bundle(
                cam, self._bundle_identity(), MINIMAL_ELF32_ARM, MINIMAL_ELF32_ARM, b"", False,
                root=Path(tmp),
            )
            self.assertEqual(cam.writes, [], "Onboarding must never write to the camera")
            with zipfile.ZipFile(zip_path, "r") as zf:
                names = set(zf.namelist())
                for proc_path in wanted:
                    self.assertIn("proc/" + Path(proc_path).name + ".txt", names)
                self.assertEqual(zf.read("proc/kallsyms.txt"), wanted["/proc/kallsyms"])
                self.assertEqual(zf.read("proc/uipc.txt"), wanted["/proc/osal/uipc"])
                # comm and maps must not collide in the flattened proc/ layout.
                self.assertEqual(zf.read("proc/comm.txt"), b"im.elf\n")
                self.assertEqual(zf.read("proc/maps.txt"), wanted["/proc/149/maps"])

    def test_onboarding_bundle_reports_failed_proc_reads(self):
        """A missing proc entry is recorded as a failure, not dropped quietly."""
        cam = _FakeSenserCam({"/lib/libc.so.6": b"FAKE_LIBC"})
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = build_onboarding_bundle(
                cam, self._bundle_identity(), MINIMAL_ELF32_ARM, MINIMAL_ELF32_ARM, b"", False,
                root=Path(tmp),
            )
            with zipfile.ZipFile(zip_path, "r") as zf:
                report = json.loads(zf.read("compatibility_report.json").decode("utf-8"))
                reads = report["proc_reads"]
                self.assertEqual(sorted(reads), sorted(set(ONBOARDING_PROC_FILES)))
                for entry in reads.values():
                    self.assertEqual(entry["status"], "error")
                    self.assertIn("130", entry["detail"])
                self.assertIn("<read error:", zf.read("proc/kallsyms.txt").decode("utf-8"))

    def test_onboarding_bundle_flags_a_withheld_kallsyms(self):
        """Zeroed symbol addresses are recorded, never presented as a good capture."""
        kallsyms = b"00000000 t _stext\n00000000 T memcpy\n"
        cam = _FakeSenserCam(
            {"/lib/libc.so.6": b"FAKE_LIBC", "/proc/kallsyms": kallsyms}
        )
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = build_onboarding_bundle(
                cam, self._bundle_identity(), MINIMAL_ELF32_ARM, MINIMAL_ELF32_ARM, b"", False,
                root=Path(tmp),
            )
            with zipfile.ZipFile(zip_path, "r") as zf:
                report = json.loads(zf.read("compatibility_report.json").decode("utf-8"))
            kread = report["proc_reads"]["/proc/kallsyms"]
            self.assertEqual(kread["status"], "read")
            self.assertEqual(kread["lines"], 2)
            self.assertEqual(kread["zero_address_lines"], 2)

    def test_onboarding_bundle_keeps_an_empty_read_empty(self):
        """E0757: the ILCE-7M3 answered every procfs probe with an empty payload.

        Two things must survive that result.  An empty success stays an empty
        success in the report (``status: read``, 0 bytes) with no invented
        content, and ``/proc/uptime`` — a pseudo-file the kernel reports with a
        non-zero length — is captured so it can separate "Senser will not serve
        procfs" from "Senser will not serve what stat() calls zero bytes".
        """
        self.assertIn("/proc/uptime", ONBOARDING_PROC_FILES)
        cam = _FakeSenserCam(
            {
                "/lib/libc.so.6": b"FAKE_LIBC",
                "/proc/uptime": b"12345.67 89.10\n",
                "/proc/kallsyms": b"",
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = build_onboarding_bundle(
                cam, self._bundle_identity(), MINIMAL_ELF32_ARM, MINIMAL_ELF32_ARM, b"", False,
                root=Path(tmp),
            )
            self.assertEqual(cam.writes, [], "Onboarding must never write to the camera")
            with zipfile.ZipFile(zip_path, "r") as zf:
                report = json.loads(zf.read("compatibility_report.json").decode("utf-8"))
                self.assertEqual(zf.read("proc/uptime.txt"), b"12345.67 89.10\n")
                self.assertEqual(zf.read("proc/kallsyms.txt"), b"")
            uptime = report["proc_reads"]["/proc/uptime"]
            self.assertEqual(uptime["status"], "read")
            self.assertEqual(uptime["bytes"], len(b"12345.67 89.10\n"))
            empty = report["proc_reads"]["/proc/kallsyms"]
            self.assertEqual(empty["status"], "read")
            self.assertEqual(empty["bytes"], 0)
            self.assertEqual(empty.get("lines", 0), 0)

    def test_run_setup_fails_cleanly_when_senser_times_out(self):
        import io
        import types
        from contextlib import redirect_stdout
        from tools import setup_usb_debugger

        fake_usb_mod = types.SimpleNamespace(senserShellCommand=lambda **kw: None)
        fake_pmca = types.SimpleNamespace(commands=types.SimpleNamespace(usb=fake_usb_mod))
        buf = io.StringIO()
        with (
            mock.patch.object(setup_usb_debugger, "ensure_pmca_on_path", return_value=Path(".")),
            mock.patch.object(
                setup_usb_debugger,
                "detect_msc_camera",
                return_value={"model_name": "ILCE-6400", "model_code": "0032850340", "firmware_version": "2.00"},
            ),
            mock.patch.object(setup_usb_debugger, "ensure_payload_binaries", return_value={}),
            mock.patch.dict("sys.modules", {"pmca": fake_pmca, "pmca.commands": fake_pmca.commands, "pmca.commands.usb": fake_usb_mod}),
            redirect_stdout(buf),
        ):
            rc = setup_usb_debugger.run_setup(skip_post_boot_test=True)
        out = buf.getvalue()
        self.assertEqual(rc, 1)
        self.assertIn("[ERROR] Senser service-mode session did not complete", out)
        self.assertNotIn("Deployed and verified!", out)

    def test_run_setup_refuses_an_unqualified_body_before_service_mode(self):
        """E0758: a registered-but-unqualified body never reaches the camera on this path.

        The ILCE-7M3 pins its own captured driver pair, so the digest check would pass and the
        session would already have switched the camera into service mode before the payload
        gate said no.  The refusal has to happen before ``senserShellCommand``.
        """
        import io
        import types
        from contextlib import redirect_stdout
        from tools import setup_usb_debugger

        senser_calls = []
        fake_usb_mod = types.SimpleNamespace(
            senserShellCommand=lambda **kw: senser_calls.append(kw)
        )
        fake_pmca = types.SimpleNamespace(commands=types.SimpleNamespace(usb=fake_usb_mod))
        buf = io.StringIO()
        with (
            mock.patch.object(setup_usb_debugger, "ensure_pmca_on_path", return_value=Path(".")),
            mock.patch.object(
                setup_usb_debugger,
                "detect_msc_camera",
                return_value={
                    "model_name": "ILCE-7M3",
                    "model_code": "0032829540",
                    "firmware_version": "4.03",
                },
            ),
            mock.patch.object(
                setup_usb_debugger,
                "ensure_payload_binaries",
                side_effect=AssertionError("payload binaries must not be fetched for ILCE-7M3"),
            ),
            mock.patch.dict(
                "sys.modules",
                {
                    "pmca": fake_pmca,
                    "pmca.commands": fake_pmca.commands,
                    "pmca.commands.usb": fake_usb_mod,
                },
            ),
            redirect_stdout(buf),
        ):
            rc = setup_usb_debugger.run_setup(skip_post_boot_test=True)
        out = buf.getvalue()
        self.assertEqual(rc, 2)
        self.assertEqual(senser_calls, [])
        self.assertIn("PMCA tweaks) only", out)
        self.assertIn("no Senser service-mode session was started", out)
        self.assertNotIn("[2/4]", out)
        self.assertNotIn("[3/4]", out)


if __name__ == "__main__":
    unittest.main()
