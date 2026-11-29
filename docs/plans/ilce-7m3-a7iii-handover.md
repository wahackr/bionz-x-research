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
| **PMCA tweaks** (Sony's own settings, e.g. recording cap) | Senser service-mode session only. No kernel addresses. | Reachable now, one PR away |
| **Runtime mods** (Mod Loader v2, touch menu, open gate, silent shutter) | live 4.03 address map → qualified debugger spec → 7M3-built payloads → new MLv2 shim range → per-mod port | Blocked on a live capture from this body |

## Camera identity (observed on a physical body)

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

## Why the app refuses this body today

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

- [ ] **1. Onboarding capture gap** — highest value, smallest change.
      `tools/setup_usb_debugger.py:52-59` (`ONBOARDING_PROC_FILES`) reads `/proc/version`, `cpuinfo`,
      `modules`, `partitions`, `cmdline`, `iomem`, but **not** `/proc/kallsyms`, `/proc/osal/uipc`,
      or `/proc/149/maps`. Those are the documented sources for exactly the fields this body is
      missing: the a6400 kernel map came from a live `/proc/kallsyms` read
      (`src/a6400/targets/bodies/ilce_6400.py:41,97-106`, E0348, 976,469 B), and `uipc_queues` from a
      live `/proc/osal/uipc` read (`src/a6400/targets/bodies/_common.py:38`,
      `bodies/ilce_7rm4a.py:93`). Extend the fake camera in `tests/test_setup_usb_debugger.py:112-137`.
      Acceptance: the bundle writes `proc/kallsyms.txt`, `proc/uipc.txt`, `proc/maps.txt`; all tests pass.
- [x] **2. Close the fail-open** — independent branch.
      Done on branch `fix/close-mod-manager-fail-open`. `_mlv2_layout()` (`camera_service.py:68`) now
      backs the three former `TARGET_MLV2_LAYOUTS.get(target_id, TARGET_MLV2_LAYOUTS["ilce_6400"])`
      lookups (`:353`, `:389`, `:1057`) and raises `KeyError` naming the target instead of handing out
      a6400 hook addresses. A debugger-active camera whose model resolves to no spec now reports
      `qualification: "unverified"` and `bootstrap_mode: "unknown"`, and its `detail` says the model is
      not a registered debugger target (`:545`). `plan_install` appends a blocking error when
      `cam_spec is None` (`:821`) instead of staying silent, so `execute_install` raises. The
      `TARGET_MLV2_LAYOUTS.get(inspect_target_id, {})` classification lookup is left alone — it can only
      leave `hook_state` unknown and never writes. Tests: `tests/test_mod_manager.py` 24 → 27.
      **Still open, found while doing this:** `:509` invents `default_model = "ILCE-6400"` (or
      `"ILCE-6400A"`) from the UI profile whenever MSC identity is unavailable, and `:513` then looks
      *that* string up to pick `spec`. A debugger daemon that answers without an MSC read is therefore
      still stamped with the dropdown body's qualification. Not changed here because several tests and the
      UI header depend on that fallback; needs its own decision.
- [ ] **3. Hardware step — the owner runs this, the agent instructs.**
      Scan Camera → **Send diagnostics (read-only)**. Bundle lands under `artifacts/onboarding/*.zip`.
      Nothing is written to the camera. Report the zip path and the `proc/kallsyms.txt` contents back.
- [ ] **4. Decide from the real 4.03 map.**
      If the live gadget symbol addresses match `ilce_7m3.py:24-32` (decoded from the **4.04** packaged
      updater), the offline map is validated for the live body and a `DebuggerTargetSpec` for
      `ilce_7m3` can be added, pinning this body's own digests. If they differ, record the true 4.03
      map as a new evidence record first — do not overwrite the 4.04 claims.

## Guardrails

- **Do not** add an `ilce_7m3` `DebuggerTargetSpec` with `bootstrap_mode="senser_ff01"` without an
  explicit qualification gate. It flips `detect_camera` to `state: "msc_verified"`
  (`camera_service.py:559-576`), which removes the block at `:658-662` and makes the **un-gated**
  PMCA tweak path reachable (`:1219-1241`). Runtime mods stay blocked by the catalog mismatch at
  `:771-786`, but tweaks would start being written to an unqualified body.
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

## Where things stand

Branch `fix/show-guided-diagnostics-result` carries: the live 4.03 identity recorded into the
`ILCE_7M3` reference profile plus its evidence receipt; the wizard now renders the read-only
onboarding result in its own output panel instead of proxying a click into the Tools & Setup panel.
`ILCE_7M3` remains `STATUS_REFERENCE` (asserted at `tests/test_target_profiles.py:95`).
