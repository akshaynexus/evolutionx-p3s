# Evolution X Branch Evaluation (`cnb` vs `cnb-q2`)

Evaluated on 2026-12-22 against `https://github.com/Evolution-X/manifest` and `https://github.com/Evolution-X/vendor_evolution`.

## Decision: Use `cnb`

**Selected base:** `cnb` (`Evolution-X/manifest` commit `201768fd`, `Evolution-X/vendor_evolution` commit `be548985`).

| Criterion | `cnb` | `cnb-q2` |
| --- | --- | --- |
| AOSP base tag | `refs/tags/android-17.0.0_r1` | `refs/tags/android-17.0.0_r2` |
| Lineage base branch | `refs/heads/lineage-24.0` | `refs/heads/lineage-24.2` (mixed pins to `lineage-24.0`) |
| Release config (`lunch`) | `cp2a` (`lineage_p3s-cp2a-userdebug`) | QPR2 bringup |
| Evolution X version | `12.5` (actively updated 2026-12-21) | Early bringup (last `vendor_evolution` commit 2026-12-16: initial rebrand) |
| Feature completeness in `snippets/evolution.xml` | Complete (`art`, `external/FadingEdgeLayout`, `external/bouncycastle`, `external/libpng`, `external/pffft`, `external/piex`, `external/steam-audio`, `frameworks/opt/net/wifi`, `evolution/OTA`, `vendor/gms`, etc.) | Incomplete: multiple Evolution X forks reverted to AOSP/Lineage (`art`, `external/*`, `frameworks/opt/net/wifi`, `system/libhwbinder`, `system/memory/libmeminfo`, `evolution/OTA`) |
| Samsung SLSI / `lineage24-p3s` compatibility | Exact match (`android-17.0.0_r1` / `lineage-24.0` / `cp2a`) | Unverified against `lineage-24.0` Samsung SLSI HALs (`hardware/samsung_slsi-linaro/*` only has `lineage-24.0`) |

## Summary

`cnb-q2` is still in early bringup and lacks several core Evolution X repositories and matching `lineage-24.2` Samsung SLSI HAL branches. `cnb` is stable, complete, matches the requested `lunch lineage_p3s-cp2a-userdebug` target, and aligns directly with the `lineage-24.0` Exynos 2100 HAL stack.
