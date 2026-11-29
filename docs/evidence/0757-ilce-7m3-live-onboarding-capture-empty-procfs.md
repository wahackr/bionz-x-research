# E0757 — ILCE-7M3 live onboarding capture: the driver pair reproduces the 4.03 contributor receipt byte for byte, and every /proc read comes back empty

Date: 2026-11-29. One read-only PMCA Senser service-mode session against the physical
**ILCE-7M3** attached to the Windows 10 host. No write, no firmware change, no SD change.

## Input and tool identity

| Item | Identity |
| --- | --- |
| Host | Windows 10 Home 10.0.19045, Python 3.15.2 |
| Code | branch `feat/onboarding-kernel-symbol-capture` @ `b3c6c2a` (capture path `cbe3082`) |
| GUI environment | `.venv-gui/` from `requirements-gui.txt`; `--self-test` → `"ok": true` |
| PMCA-RE | `Sony-PMCA-RE/` at `a82f5baaa8e9c3d9f28f94699e860fb2e48cc8e0` (= upstream `master` HEAD, and the commit pinned at `tools/research/a6400a_senser_acquire.py:29`) |
| Command | `.\.venv-gui\Scripts\python.exe -m tools.mod_manager_gui` → **Scan Camera** → **Send diagnostics (read-only)** |
| Code path | `CameraService.collect_onboarding_bundle` (`src/a6400/mod_manager/camera_service.py:1400`) → `run_senser` → `senserShellCommand(driverName="libusb")` → `build_onboarding_bundle` (`tools/setup_usb_debugger.py:196`) |
| Bundle | `artifacts/mod-manager/artifacts/onboarding/ILCE-7M3-FW4.03-20261129-203732.zip`, 631,622 B, sha256 `017682330382a32971cb485d4d86f0c1b749190fe756615dd4fe526b3a68aea9` |

The zip holds proprietary camera binaries and is **not** committed; only its hashes are recorded here.

## Serviced operations (all reads, all through Senser FileControl)

| Path | Bytes | sha256 |
| --- | ---: | --- |
| `/usr/kmod/usb_extcmd.ko` | 14,796 | `e9ab051a9214879f6450f87775497564e73ab43c73090cc6003cd27e59191829` |
| `/usr/lib/libusbcmd.so` | 15,996 | `23b94deb094d31f160cfe1d46330f2425e94d4801dfccb66720c4cf4b81cfb7e` |
| `/lib/libc.so.6` | 984,292 | `bc93700df79ac8f67356e4dbf5ab5c4c656865455e18ef2860acc178f5186bc2` |
| `/etc/ld.so.preload` | absent | `preload_existed: false`; the zip entry is the empty-string digest |
| MSC identity (`GetModelInfo`) | — | `ILCE-7M3`, product code `0032829540`, firmware `4.03` |

`usb_extcmd.ko` normalizes to `591d4eff7363b8002e30d6e41a47069983312c09c98dde2d83a12b33c64e026b`
(`normalized_valid: true`, `normalized_reason: null`).

## Observations

1. **The live identity and both driver-pair digests reproduce [the contributor export](external-ilce7m3-403-onboarding/README.md)
   exactly** — model, product code, firmware, both sizes, both digests, `/etc/ld.so.preload` absent.
   Two independent captures agree byte for byte, so the identity table in
   `src/a6400/targets/bodies/ilce_7m3.py` is no longer a single-source claim. Inference, not
   observation: the 2026-11-28 receipt records no serial or USB instance id, so "the same physical
   body" rests on the matching model, firmware version and four identical digests, not on a serial.
2. **`libusbcmd.so` is byte-identical to the ZV-E10 / ILCE-6400A build** — it equals
   `ZVE10_LIBUSBCMD_SHA256` at `src/a6400/targets/usb_debugger_compat.py:57-59` at the same size
   15,996 B. The bundle reports `matches_verified_baseline: false` because
   `is_verified_libusbcmd` (`:43-45`) tests only `VERIFIED_LIBUSBCMD_VARIANTS` (`:37-40`), the two
   ILCE-6400/7C variants; the ZV-E10 digest is accepted per-body through
   `DebuggerTargetSpec.accepted_libusbcmd_variants` (`:106`). The `false` is correct and is **not**
   a contradiction of the equality above.
3. **`usb_extcmd.ko` matches neither verified baseline.** Its normalized digest is neither
   `9d7c97bdb8015cde3882d39379a18ebb2b0678ba5b517e50e620a5f54019d0d8` (`:24-26`) nor
   `1083cadde9dda2534585c1571fc1b320781fdeccb43cfc648e1d342dba55620f` (`:53-55`), while its size
   14,796 B equals `ZVE10_USB_EXTCMD_SIZE` (`:52`). Same-sized kernel module, different content;
   identical userspace library. This is the asymmetry the handover plan called the most useful lead,
   and it is now confirmed on the host with the camera attached.
4. **Every `/proc` read returned zero bytes with `status: "read"`.** All ten entries in
   `compatibility_report.json` → `proc_reads` report `bytes: 0`; `/proc/kallsyms` additionally
   reports `lines: 0, zero_address_lines: 0`. No exception was raised — the empty result is an
   empty success, which is exactly why `proc_reads` exists (`tools/setup_usb_debugger.py:243-261`).
   The ten paths are the six originals plus `/proc/kallsyms`, `/proc/osal/uipc`, `/proc/149/comm`
   and `/proc/149/maps` added in `cbe3082`.
5. The camera entered service mode and came back. Windows records the service-mode instance
   `USB\VID_054C&PID_0336\5&2FB7F93C&0&4` (setup class `USBDevice`, i.e. bound to the staged libwdi
   WinUSB package `oem165.inf`), and after the session the mass-storage instance reappeared as
   `USB\VID_054C&PID_0C02\CA86404564FF`. The screen showed the normal viewfinder afterwards.

## Stop condition and limit

**The Senser FileControl path cannot capture `/proc` on this body.** `SonySenserCamera.readFile`
(`Sony-PMCA-RE/pmca/usb/sony.py:1016-1017`) sends a FileControl READ for the name only, and the
camera firmware answers with an empty payload for procfs pseudo-files while it returns real bytes
for regular files on the mounted filesystems (`/usr/kmod`, `/usr/lib`, `/lib` all read fine).
Inference, not observation: the firmware sizes the reply from `stat`, and procfs entries report
size 0. Nothing in this run distinguishes that from any other firmware-side reason for an empty
reply, and no probe of the camera's FileControl implementation was made.

Consequence: plan task 1's acceptance ("the bundle writes `proc/kallsyms.txt`, `proc/uipc.txt`,
`proc/maps.txt`") is met *literally* — the entries exist — but the goal it served, a live address
map for 4.03, is **not** reachable through this path. Plan task 3 produced no address-map input,
so task 4 stays blocked. The a6400's 976,469 B `/proc/kallsyms` (E0348) came through the native
USB debugger (`docs/NATIVE_USB_DEBUGGER.md:239`: a userspace handler registered on
`/dev/usb/usb_extcmd`, feature 0x23), which requires installing a payload — a camera write — and
observation 3 is precisely the mismatch the debugger compatibility guard exists to refuse.

## Host driver state this run depended on

- The first attempt, before the `pnputil` step below, produced **no bundle at all**: no `artifacts/onboarding/`, no
  `receipts/`, only `custom_mods/` and the `webview2/` profile. Cause read from SetupAPI: the
  camera node was bound to `usbstor.inf` / service `USBSTOR`, so PMCA could not open it as a
  libusb mass-storage device (`pmca/commands/usb.py:661-666` prints "Only libusb drivers are
  supported for switching to service mode" and returns without raising; `run_senser`
  (`camera_service.py:187-216`) turns that silence into `DriverMissing` at `:212`).
- `pnputil /remove-device "USB\VID_054C&PID_0C02\CA86404564FF"` (elevated, operator-run) plus a
  replug moved the node onto the already-staged device-specific package `oem105.inf`
  (original `ilce-7m3.inf`, provider libwdi) / service `WinUSB`. Neither `oem105.inf` nor
  `oem165.inf` is a `bionzx_*.inf`, so `our_driver_packages()` (`usb_driver.py:524`) never claims
  or removes them.
- A source checkout cannot rebind by itself: `wdi-simple.exe` (`bundled_tools/libwdi/`,
  `usb_driver.py:40`) is produced only by `installer/build_wdi_simple.ps1`, which needs the VS2022
  C++ workload this host does not have. `helper_status()["verified"]` is therefore false and
  `_driver_swap` (`camera_service.py:115-124`) yields without binding.

## After the session

As of the last host check the camera presents **no** USB instance: `0C01`, `0C02`, `0336` and a Sony
HID `054C:0994` are all `CM_PROB_PHANTOM`, and an unrelated `USB\VID_0000&PID_0002` node reports
`CM_PROB_FAILED_POST_START`. The camera itself was on and showing the viewfinder, so this is a
stalled USB gadget on the camera side, not a reboot. Because no debugger is installed and the
Senser session had ended, camera responsiveness could not be re-checked through `/proc/uptime`;
the operator's visual confirmation of the viewfinder is the only liveness evidence on record.

A later host check the same evening leaves every claim above intact: `USB\VID_054C&PID_0994`
(Sony HID, both its parent and child nodes) stood at status `OK`, with `0C01`, `0C02` and `0336`
still phantom — so the gadget re-enumerated by itself and the stall described above was transient.
Which composite mode the camera was in at that moment was not checked, and no reboot was observed.

## Repeatability

Re-run needs: the camera in **Mass Storage** (`USB Connection` setting), the `0C02` node bound to
`WinUSB`, and the pinned PMCA-RE checkout. The bundle name carries the capture timestamp, so a
repeat writes a new zip rather than overwriting this one. The empty `/proc` entries are expected to
reproduce; observation 1–3 should reproduce byte for byte.

## Next boundary

1. Falsify the `stat`-size inference cheaply: add one pseudo-file with a non-zero size that the
   firmware can see (for example `/proc/uptime`) to `ONBOARDING_PROC_FILES` and repeat the session.
   A non-zero reply means the emptiness is per-file and procfs reading may be recoverable; another
   zero means FileControl simply will not serve procfs and the path is closed.
2. Get the 4.03 address map **offline** instead: decode the Sony ILCE-7M3 **4.03** packaged updater
   the same way E0482 decoded 4.04, then compare against `ilce_7m3.py:24-32` — that is plan task 4
   and it needs no camera contact.
3. Excluded: Senser `readMemory` (`pmca/usb/sony.py:1025-1026`) and any physical-memory sweep — the
   E0314/E0647 class, where an external abort becomes a warm reboot. Also excluded without explicit
   scope: installing the debugger payload, which observation 3 gives the project a concrete reason
   not to do on this body.
