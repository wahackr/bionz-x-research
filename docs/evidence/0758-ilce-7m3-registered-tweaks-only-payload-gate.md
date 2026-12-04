# E0758 — ILCE-7M3 registered as a tweaks-only debugger target behind an explicit payload gate

Date: 2026-11-29. **This is a code-and-contract record, not a hardware observation: no camera
contact, no USB handle opened, no Senser session, no firmware change, no SD change.** Every
camera-side number quoted here was produced by [E0757](0757-ilce-7m3-live-onboarding-capture-empty-procfs.md);
everything else is a test run against the repository's fake camera transport.

## Decision under record

Owner decision on 2026-11-29, after E0757 closed the live `/proc` route:

1. Register `ILCE-7M3` in `USB_DEBUGGER_TARGETS` so the Mod Manager stops answering "not supported
   yet" and Sony's own PMCA tweak path (recording limit, language, …) becomes reachable on the
   owner's body.
2. Close the 4.03-vs-4.04 address-map mismatch by the **owner updating the body to 4.04 with Sony's
   official updater** — explicitly *not* by decoding the 4.03 packaged updater offline (which was
   plan task 4's route, now dropped), and *not* by any live Senser memory read.

## What the registry entry pins

`src/a6400/targets/usb_debugger_compat.py:224-246` (`"ilce_7m3"`), values from E0757:

| Field | Value |
| --- | --- |
| `model_name` / `firmware_versions` | `ILCE-7M3` / `("4.03",)` |
| `qualification` | `reference` |
| `bootstrap_mode` | `senser_ff01` |
| `usb_extcmd.ko` | 14,796 B, normalized `591d4eff7363b8002e30d6e41a47069983312c09c98dde2d83a12b33c64e026b`, exact `e9ab051a9214879f6450f87775497564e73ab43c73090cc6003cd27e59191829` |
| `usb_extcmd_reference_paths` | `()` — no reference file ships, because the normalized digest matches neither verified baseline (`9d7c97bd…`, `1083cadd…`) |
| `libusbcmd.so` | 15,996 B `23b94deb094d31f160cfe1d46330f2425e94d4801dfccb66720c4cf4b81cfb7e` = `ZVE10_LIBUSBCMD_SHA256`, the same build the ZV-E10 / ILCE-6400A entries accept |
| `debugger_payload_qualified` | `False` |

A match against these values now means **"this is the same body we captured"**, never "this body is
ABI-equivalent to an ILCE-6400". That distinction is the reason for the new field.

## The new contract: `debugger_payload_qualified` is the write gate

`DebuggerTargetSpec.debugger_payload_qualified` (`usb_debugger_compat.py:126`, documented at
`:103-105`) states whether a debugger **payload build has ever run on this body**. It defaults to
`True` so the four previously registered bodies keep their exact behaviour, and it is `False` only
for `ilce_7m3`. `verify_camera_debugger_compatibility` folds it into the verdict
(`:333`, refusal at `:347-355`, verdict fields `:358` and `:360`) so `compatible` is false and `reason` reads *"no debugger payload build
is qualified for ILCE-7M3…"* **even when both driver digests match** — the case that matters, because
the pin is the body's own capture and therefore does match.

The gate is enforced at four places, because the compatibility verdict is not on every write path:

| Path | Enforcement | Behaviour on an `ILCE-7M3` |
| --- | --- | --- |
| Scan Camera state | `src/a6400/mod_manager/camera_service.py:559-581` | new `state: "msc_tweaks_only"` — not `msc_verified`, not `msc_unsupported`; UI pill reads "Mass Storage Ready · Sony camera settings only" (`tools/mod_manager_ui/app.js:184`, `styles.css:181-189`), wizard says the model supports Sony's own camera settings and that mods are not qualified (`app.js:1285-1289`) |
| Sony PMCA tweaks (Senser `TweakInterface`) | unchanged, deliberately un-gated | **allowed**; persists in Sony's own backup area until toggled off (`apply_tweaks`, `camera_service.py:246-268`) — not RAM-only |
| Read-only diagnostics bundle | `collect_onboarding_bundle` | allowed; this is the path E0757 ran |
| Runtime mods / MLv2 sync | `camera_service.py:799-804` in `plan_install`, plus the untouched catalog whitelists (`src/a6400/mod_manager/catalog.py:166`, `:523`) | refused (two independent blocks) |
| Debugger bootstrap from the app | `camera_service.py:884-892` | raises **before** the service-mode switch; nothing written |
| `tools/setup_usb_debugger.py` deploy | `:346-357` | prints the refusal and returns exit 2 **before** `senserShellCommand`, and never calls `ensure_payload_binaries()` (so no a6400 payload is downloaded for a body that cannot take it); `--check-only` still performs the read-only capture |
| `tools/deploy_native_usb_debugger.py` | `:102-123` | `--target ilce_7m3` is now selectable and stops with `Camera driver/API differs from qualified target spec: …` and receipt `state: stopped_before_payload_upload` |

## Explicit non-claims

- **No status label.** The a7 III earns none under `docs/STATUS_LABELS.md`; `ILCE_7M3` stays
  `STATUS_REFERENCE` (`src/a6400/targets/bodies/ilce_7m3.py`, asserted at
  `tests/test_target_profiles.py:95`).
- **No 4.03 address map.** The gadget symbol addresses in `ilce_7m3.py:24-32` remain offline-sourced
  from the **4.04** packaged updater (E0482) and are unvalidated against the 4.03 build the body
  actually runs. Map frontier **F02** stays open.
- **No payload was ever run on this body**, and no debugger is installed on it.
- **The tweaks path was not executed on the camera in this record.** The apply-success evidence below
  is a fake-transport test (`recLimit` flipped, Senser called once). A live tweak write needs the
  owner's explicit go-ahead and is a camera write.
- Registering the body does not make it a mod target: no `mods/ilce_7m3/`, no `7m3_layout.py`, no
  `TARGET_MLV2_LAYOUTS` entry (`camera_service.py:46`), and `SUPPORTED_CATALOG_TARGETS` is still
  `("ilce_6400", "ilce_6400a")`.

## Known limits, recorded rather than hidden

- `find_debugger_target_by_model("ILCE-7M3", "4.04")` still resolves to `ilce_7m3`: the resolver
  falls back to the only entry for a model when the firmware string is unlisted
  (`usb_debugger_compat.py:268-287`, fallback `return candidates[0]` at `:287`). A 4.04 body is therefore judged against the 4.03 pin.
  Harmless while every write path is gated by the payload flag, and asserted as-is in
  `tests/test_usb_debugger_compat.py:173-180`. Tightening the resolver would change the state
  reported for other bodies and belongs with the plan's fail-open task (task 2), which is **not**
  done: `camera_service.py:525` still stamps `qualification: "verified"` for an unregistered body.
- The pin describes the **4.03** build only. After the owner updates to 4.04, the driver pair must be
  re-captured before anything here can be re-qualified; the spec notes say so inline.

## Verification (offline, this host)

| Command | Result |
| --- | --- |
| `.\venv\Scripts\python.exe -m unittest tests.test_usb_debugger_compat tests.test_mod_manager tests.test_setup_usb_debugger -q` | `Ran 41 tests … OK (skipped=3)` |
| `.\venv\Scripts\python.exe -m unittest discover -s tests -q` | `Ran 2792 tests in 80.990s — OK (skipped=384)` |
| `.\.venv-gui\Scripts\python.exe -m tools.mod_manager_gui --self-test` | `"ok": true` (import/asset check; `run_self_test` opens no USB handle, `tools/mod_manager_gui.py:908`) |

New tests and what they pin:

- `tests/test_usb_debugger_compat.py:148-180` — the entry exists, carries the E0757 sizes/digests,
  has no reference file, resolves on `4.03`, and (limit above) also on `4.04`.
- `tests/test_usb_debugger_compat.py:182-213` — with a spec re-pinned to **synthetic** bytes
  (`_minimal_elf32_arm()`, no proprietary binaries), both digests match yet `compatible` is false
  with the payload reason; flipping only `debugger_payload_qualified` makes the same bytes pass, so
  the refusal is the gate and not a digest mismatch in disguise.
- `tests/test_mod_manager.py` `test_ilce_7m3_msc_body_gets_pmca_tweaks_and_refuses_every_write_path`
  — `msc_tweaks_only` detection, a tweaks-only plan with no blocking errors, `execute_install`
  success with `applied_tweaks["recLimit"]` true and `receipt["bootstrap"] is None` and
  `receipt["mlv2_sync"] is None` and one Senser call, a runtime-mod plan that blocks, and
  `_bootstrap_debugger` raising with "bootstrap is refused" while the Senser call count stays 1.
- `tests/test_setup_usb_debugger.py` `test_run_setup_refuses_an_unqualified_body_before_service_mode`
  — exit 2, zero `senserShellCommand` calls, no payload fetch, and neither step `[2/4]` nor `[3/4]`
  printed.

## Commits

Branch `feat/register-ilce-7m3-tweaks-only`: `83d37d0` (registry + payload gate + setup-tool skip),
`e72d713` (`msc_tweaks_only` state and the three camera_service refusals), `81f4d90` (UI pill and
wizard), `7c11749` (setup-tool refusal before service mode).

## Repeatability

Re-running needs nothing but the checkout: no camera, no PMCA-RE checkout beyond what
`find_pmca_dir()` resolves, no network (the payload-download test uses a fake fetcher). A live
re-check of the same identity is E0757's own repeatability section.

## Next boundary

1. **Owner action, outside the project's test boundary:** update the body to 4.03→4.04 with Sony's
   official updater. The project does not install firmware; this is the owner's own action on their
   own camera.
2. Re-run the read-only onboarding capture on 4.04 and compare the driver pair against this pin.
   If the digests move, this entry is superseded by the new capture, not edited.
3. If 4.04's driver pair matches the E0482 4.04 expectations, the address-map question (F02) may
   become answerable offline against the 4.04 updater the profile already used. Even then
   `debugger_payload_qualified` stays `False` until a payload build actually runs on the body — and
   that run is a camera write needing explicit scope, since `usb_extcmd.ko` matches no verified
   baseline.
4. Still open and independent: plan task 2 (the `spec is None` fail-open at `camera_service.py:525`
   and the three `TARGET_MLV2_LAYOUTS` silent fallbacks at `:334`, `:370`, `:1008`).
