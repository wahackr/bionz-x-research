# ILCE-7M3 (a7 III) handover — continue on the Windows host

Recorded 2026-11-29. Plans are not evidence; every claim below points at a file and line, or at
[the 4.03 onboarding receipt](../evidence/external-ilce7m3-403-onboarding/README.md).

This document is written for an agent continuing the work on the machine that has the camera
attached. The findings were verified on a Linux checkout with no camera; re-verify only what you
act on, do not re-derive the rest.

## Goal

Make the Mod Manager usable with a Sony **ILCE-7M3 (a7 III)**. The owner has the body physically
available on a Windows 10 host, so every hardware step is now possible.

Two roads, deliberately separated — they are not the same job:

| Road | Needs | Status |
| --- | --- | --- |
| **PMCA tweaks** (Sony's own settings, e.g. recording cap) | Senser service-mode session only. No kernel addresses. | Reachable on `feat/register-ilce-7m3-tweaks-only` (E0758); the live write still needs the owner's go-ahead |
| **Runtime mods** (Mod Loader v2, touch menu, open gate, silent shutter) | address map for the firmware the body runs → qualified debugger spec → 7M3-built payloads → new MLv2 shim range → per-mod port | Blocked: refused by `debugger_payload_qualified=False`, and the map route now runs through the owner updating to 4.04 |

## Camera identity (observed on a physical body)

Reproduced byte for byte by a second, independent capture on the Windows host on 2026-11-29
([E0757](../evidence/0757-ilce-7m3-live-onboarding-capture-empty-procfs.md)), so this table is no
longer a single-source claim.

| Field | Value |
| --- | --- |
| Model | `ILCE-7M3` |
| GetModelInfo product code | `0032829540` |
| Running firmware | `4.03` |
| Mass Storage USB id | `054C:0C02` |
| Sony service-mode USB id | `054C:0336` |
| `/etc/ld.so.preload` | absent |
| `/usr/kmod/usb_extcmd.ko` | 14,796 B, normalized sha256 `591d4eff7363b8002e30d6e41a47069983312c09c98dde2d83a12b33c64e026b` |
| `/usr/lib/libusbcmd.so` | 15,996 B, sha256 `23b94deb094d31f160cfe1d46330f2425e94d4801dfccb66720c4cf4b81cfb7e` |

The `libusbcmd.so` digest is **byte-identical to the ZV-E10 / ILCE-6400A library** already accepted
at `src/a6400/targets/usb_debugger_compat.py:56-59` and `:170`. The normalized `usb_extcmd.ko`
digest matches **neither** verified baseline (`9d7c97bd…` at `:24-26`, `1083cadd…` at `:53-55`).
That asymmetry is the single most useful lead for this body.

## Why the app refused this body before task 5

Line numbers below are pre-task-5 and kept as they were measured; the registry and
`camera_service.py` have shifted since. The four hard-coded catalog whitelists and the
a6400-only payload paths are still exactly as described — task 5 changed only the gate, not the
catalog.

- The Mod Manager gates on a **model-name string match**, not on `TargetProfile.status`. It never
  imports `get_profile` / `DEFAULT_REGISTRY` / `TargetProfile`; its only registry import is
  `usb_debugger_compat` (`src/a6400/mod_manager/camera_service.py:17`,
  `src/a6400/mod_manager/tools_bundle.py:14`). Editing `src/a6400/targets/bodies/ilce_7m3.py`
  changes nothing about app behaviour.
- Resolver: `src/a6400/targets/usb_debugger_compat.py:222-241`. Registry `USB_DEBUGGER_TARGETS`
  (`:115-201`) holds exactly `ilce_6400`, `ilce_7c`, `ilce_6400a`, `zv_e10` → `ILCE-7M3` resolves to `None`.
- Consequence chain: `camera_service.py:577-593` returns `state: "msc_unsupported"` →
  `plan_install` blocking error `:658-662` → `execute_install` raises `:1187-1188`.
  The UI shows "…is not supported yet. Nothing was changed." (`tools/mod_manager_ui/app.js:1283-1285`).
- Four further hard-coded whitelists, all `("ilce_6400", "ilce_6400a")`:
  `src/a6400/mod_manager/catalog.py:166` and `:523`; `camera_service.py:46` (`TARGET_MLV2_LAYOUTS`);
  `tools_bundle.py:349`; `tools/mod_manager_gui.py:189` (`set_target_profile`, UI dropdown
  `tools/mod_manager_ui/index.html:32-33`).
- A 7M3 Mod Loader build is currently **unrepresentable**: `validate_mlv2_build` labels a build by
  shim address range (`tools_bundle.py:24`, `:315-319`).
- Debugger payload binaries are a6400-only (`usb_debugger_compat.py:61-82`); ZV-E10 is the sole
  per-body override (`:64-65`).
- Nothing under `mods/` mentions the a7 III. No `mods/ilce_7m3/`, no `7m3_layout.py`.
- The USB layer needs **no** work: scan filters on VID only (`src/a6400/mod_manager/usb_driver.py:195-201`),
  mass storage is classified by driver service `usbstor` rather than PID (`:204-224`), and the WinUSB
  binding allowlist already covers `0336` plus any Sony USBSTOR device (`:232-236`).

## Task order

Work one task per commit, on its own branch, then push and open a PR.

- [x] **1. Onboarding capture gap** — highest value, smallest change.
      Done on branch `feat/onboarding-kernel-symbol-capture`: `ONBOARDING_PROC_FILES` now also reads
      `/proc/kallsyms`, `/proc/osal/uipc`, `/proc/149/comm` and `/proc/149/maps`, the report carries a
      per-path `proc_reads` status, and a kallsyms that answers with all-zero addresses is recorded as
      zero rather than counted as a capture. `comm` is read because PID 149 is `im.elf` only on the
      ILCE-6400 (E0087 established that by reading it); on an unqualified body the maps file is only
      evidence once the receipt says which process it describes.
      `tools/setup_usb_debugger.py:52-59` (`ONBOARDING_PROC_FILES`) reads `/proc/version`, `cpuinfo`,
      `modules`, `partitions`, `cmdline`, `iomem`, but **not** `/proc/kallsyms`, `/proc/osal/uipc`,
      or `/proc/149/maps`. Those are the documented sources for exactly the fields this body is
      missing: the a6400 kernel map came from a live `/proc/kallsyms` read
      (`src/a6400/targets/bodies/ilce_6400.py:41,97-106`, E0348, 976,469 B), and `uipc_queues` from a
      live `/proc/osal/uipc` read (`src/a6400/targets/bodies/_common.py:38`,
      `bodies/ilce_7rm4a.py:93`). Extend the fake camera in `tests/test_setup_usb_debugger.py:112-137`.
      Acceptance: the bundle writes `proc/kallsyms.txt`, `proc/uipc.txt`, `proc/maps.txt`; all tests pass.
      **Met only formally** — [E0757](../evidence/0757-ilce-7m3-live-onboarding-capture-empty-procfs.md)
      shows the entries exist at 0 bytes on the live body; see task 4's revised route.
- [ ] **2. Close the fail-open** — implemented on PR #3
      (`fix/close-mod-manager-fail-open`), not merged. **Not independent of task 5 after all:**
      `git merge-tree` reports conflicts in `camera_service.py`, `tests/test_mod_manager.py` and this
      plan file. The resolution rule is in PR #4's comments — keep the `msc_tweaks_only` branch
      evaluated before the debugger-active branch, keep **both** `plan_install` errors (unregistered
      body, and registered-but-payload-unqualified), keep both new tests.
      Original finding below.
      `camera_service.py:525` stamps `"qualification": "verified"` when `spec is None`;
      `:771-786` only appends a blocking error when `cam_spec is not None`; `:334`, `:370`, `:1008`
      do `TARGET_MLV2_LAYOUTS.get(target_id, TARGET_MLV2_LAYOUTS["ilce_6400"])`, silently substituting
      a6400 hook addresses for an unknown body. Make `:525` report `unverified` and make the three
      lookups raise. Add tests.
- [x] **3. Hardware step — done on this host 2026-11-29, recorded as
      [E0757](../evidence/0757-ilce-7m3-live-onboarding-capture-empty-procfs.md).**
      Scan Camera → **Send diagnostics (read-only)** produced
      `artifacts/mod-manager/artifacts/onboarding/ILCE-7M3-FW4.03-20261129-203732.zip` (631,622 B,
      sha256 `01768233…`, gitignored). Nothing was written to the camera. The identity and both
      driver-pair digests reproduce the contributor receipt byte for byte — an independent second
      capture agreeing to the digest — and `/lib/libc.so.6` (984,292 B, `bc93700d…`) is a new datum.
      **`proc/kallsyms.txt` is 0 bytes, as are all nine other `proc/*.txt`:** Senser FileControl READ
      answers procfs with an empty payload while regular files read in full. The host prerequisites
      the run needed are in the runbook below.
- [x] **4. Superseded by an owner decision on 2026-11-29 — recorded in E0758, do not decode 4.03.**
      The live address map cannot come from Senser (E0757), and the offline route proposed here
      (decode the **4.03** packaged updater the way E0482 decoded 4.04) is **dropped**: the owner will
      update the body to **4.04** with Sony's official updater, which is the firmware version the
      profile's gadget symbol addresses were already taken from. So the map question becomes a
      re-capture question, and it is the owner's action on their own camera — the project never
      installs firmware. The cheap `/proc/uptime` falsification ran first (commit `6c87a35`) and
      answered 0 bytes like the other nine paths, so procfs through FileControl stays closed.
- [x] **5. Register `ILCE-7M3` behind an explicit write gate — done 2026-11-29 as
      [E0758](../evidence/0758-ilce-7m3-registered-tweaks-only-payload-gate.md).**
      `src/a6400/targets/usb_debugger_compat.py:224-246` adds the entry pinned to this body's own
      E0757 digests (no reference file: its normalized `usb_extcmd.ko` matches no baseline) with the
      new `debugger_payload_qualified=False` field, which `verify_camera_debugger_compatibility`
      folds into `compatible` so a digest match is never a licence to write. Enforcement sits at
      four points, because the verdict is not on every path: `camera_service.py:559-581` reports
      `state: "msc_tweaks_only"`, `:799-804` blocks runtime mods in `plan_install`, `:884-892` raises
      in `_bootstrap_debugger` **before** the service-mode switch, and
      `tools/setup_usb_debugger.py:346-357` returns exit 2 before `senserShellCommand` and skips the
      a6400 payload download. The UI shows the limited state instead of "not supported yet"
      (`tools/mod_manager_ui/app.js:184`, `:1285-1289`, `styles.css:181-189`).
      Commits `83d37d0`, `e72d713`, `81f4d90`, `7c11749`. Sony's own PMCA tweaks and the read-only
      diagnostics bundle stay reachable; nothing was written to the camera in this task.

## Guardrails

- **An `ilce_7m3` `DebuggerTargetSpec` with `bootstrap_mode="senser_ff01"` exists now, and the gate
  that made it safe is `debugger_payload_qualified=False`.** Do not flip that flag, and do not move
  the refusal into the compatibility verdict alone: the pin is the body's own capture, so the digests
  match and `compatible` would say yes on every path that skips the verdict. The four enforcement
  points listed in task 5 are the contract; a new installer path must consult the flag too. Without
  it, registering the body flips `detect_camera` to `state: "msc_verified"` and makes the un-gated
  PMCA tweak path reachable on a body no payload has ever run on.
- PMCA tweaks persist in Sony's own backup area until toggled off (`apply_tweaks`,
  `camera_service.py:246-268`). They are not RAM-only. State that plainly to the user before enabling.
- Follow `docs/STATUS_LABELS.md`: one label per model+firmware build, never stretch, no label without
  an evidence record. As of 2026-11-29 the a7 III earns **no** label.
- Ordinary tests must never touch USB or write to the camera (`AGENTS.MD`).
- Do not assume the a6400 debugger payload runs on the A7 III kernel. If it does not, say so and
  propose the tweaks-only target mode instead of a mod port.

## Windows host commands

Keep the existing `venv/` — `AGENTS.MD` says leave it in place. No pytest in this project.

```powershell
git fetch origin
git switch fix/show-guided-diagnostics-result
.\venv\Scripts\python.exe -m unittest discover -s tests -q
```

## Windows host runbook for the capture (observed 2026-11-29)

Prerequisites verified on the host that has the body attached. Line numbers are from
`feat/onboarding-kernel-symbol-capture` (`cbe3082`), the only branch whose `ONBOARDING_PROC_FILES`
(`tools/setup_usb_debugger.py:54-75`) carries the four address-map sources.

- GUI environment: `python -m venv .venv-gui` + `pip install -r requirements-gui.txt` (all cp315
  wheels exist for Python 3.15.2). `.\.venv-gui\Scripts\python.exe -m tools.mod_manager_gui
  --self-test` then reports `"ok": true`. The preserved `venv/` is untouched.
- PMCA-RE: cloned to the gitignored `Sony-PMCA-RE/` at `a82f5baaa8e9c3d9f28f94699e860fb2e48cc8e0`,
  which is also upstream `master` HEAD and the commit `tools/research/a6400a_senser_acquire.py:29`
  pins. `find_pmca_dir()` (`src/a6400/mod_manager/tools_bundle.py:159`) resolves it; the self-test
  never downloads.
- **The body must be in Mass Storage mode, not MTP.** PMCA-RE refuses the service-mode switch from
  anything but a libusb-opened mass-storage device (`pmca/commands/usb.py:661-666`: "Only libusb
  drivers are supported for switching to service mode"), and it prints that and returns without
  raising, which `run_senser` (`camera_service.py:187-216`) turns into a failure rather than success.
  With `USB Connection` on MTP the camera enumerates as `054C:0C01` and the session cannot start.
- **A source checkout cannot rebind the driver by itself.** `wdi-simple.exe` lives under
  `bundled_tools/libwdi/` (`usb_driver.py:40`, `helper_dir()` `:243`) and is produced only by
  `installer/build_wdi_simple.ps1` (libwdi `30df0c0e051b0132c4b9ebed8c054bc8eb3aaaec`, needs the
  VS2022 C++ workload). Without it `helper_status()["verified"]` is false, `_driver_swap`
  (`camera_service.py:115-124`) yields without binding, and `run_senser` raises `DriverMissing`
  (`:212`). Do not tell the owner to use the *Camera USB Driver…* dialog in that state.
- First attempt on this host wrote **no** bundle: no `artifacts/mod-manager/artifacts/onboarding/`,
  no `receipts/`, only `custom_mods/` and the `webview2/` profile. Cause, read from SetupAPI:
  the camera node `USB\VID_054C&PID_0C02\CA86404564FF` was bound to `usbstor.inf` / service
  `USBSTOR`, so PMCA could not open it.
- The driver store already held device-specific libwdi WinUSB packages: `oem105.inf`
  (original `ilce-7m3.inf`) for `USB\VID_054C&PID_0C02` and `oem165.inf` (original
  `sony_usb_device.inf`) for `USB\VID_054C&PID_0336`. Windows does not re-rank an existing node when
  a package is staged later, so the stale `USBSTOR` binding survived. `pnputil /remove-device
  "USB\VID_054C&PID_0C02\CA86404564FF"` (elevated) plus a replug reinstalled the node onto
  `oem105.inf` / service `WinUSB`. Neither package is a `bionzx_*.inf`, so
  `our_driver_packages()` (`usb_driver.py:524`) never claims or removes them; while WinUSB holds
  `0C02` the camera does not appear as a drive in Explorer.
- After the successful session the camera had **no** active USB instance (`0C01`, `0C02`,
  `0336` and the Sony HID `054C:0994` all `CM_PROB_PHANTOM`) while the screen showed the normal
  viewfinder — a stalled USB gadget on the camera side, not a reboot. With no debugger installed and
  the Senser session closed, `/proc/uptime` continuity could not be checked; the operator's visual
  confirmation is the only liveness evidence on record. A replug or camera power cycle restores
  enumeration before any further run; a check later the same evening found the Sony HID node
  `054C:0994` back at status `OK` on its own, so the stall was transient.

## Where things stand

Branch `fix/show-guided-diagnostics-result` carries: the live 4.03 identity recorded into the
`ILCE_7M3` reference profile plus its evidence receipt; the wizard now renders the read-only
onboarding result in its own output panel instead of proxying a click into the Tools & Setup panel.
`ILCE_7M3` remains `STATUS_REFERENCE` (asserted at `tests/test_target_profiles.py:95`).

Task 3 is executed and recorded as E0757; task 5 is done and recorded as E0758. The map carries the
body as `platform.ilce7m3` with claims C15/C16/**C17** and frontier **F02**, whose route is now "the
owner updates to 4.04, then re-capture" rather than an offline 4.03 decode.

What the owner gets on this branch: the Mod Manager recognises the a7 III, says it supports Sony's
own camera settings only, and applies tweaks if they ask it to — while every path that could write a
debugger payload refuses before the camera is even switched into service mode. What is still open:
the 4.04 re-capture, then the payload qualification (a camera write needing explicit scope), and
task 2's fail-open, which is independent of this body. Nothing about the a7 III earns a status label.
