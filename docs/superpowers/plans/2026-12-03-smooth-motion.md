# AppCounter Smooth Motion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking. The independent-dev-review workflow assigns implementation and review separately; no nested delegation is needed.

**Goal:** Add refined, noticeable, responsive motion to the existing compact dark desktop app.

**Architecture:** Keep Tkinter/ttk and existing business logic. Use cancellable after-based, monotonic-time transitions and native widget semantics. Make today's refresh incremental and enumerate processes once per refresh.

**Tech Stack:** Windows, Python 3.12 (source remains Python 3.8+ compatible), Tk 8.6, existing psutil/Pillow/pystray, PyInstaller.

**Spec:** `design-system/appcounter/MASTER.md`

## Global Constraints

- Current checkout: E:\dev\my_projects\Vibe Coding\AppCounter. Baseline HEAD 6ed7ade, initially clean tracked files.
- User explicitly requested direct implementation of the recommended design. No further design approval gate.
- Keep compact dark four-tab layout, checkmark indicators, monitoring semantics, settings and personal JSON data intact.
- No new runtime dependencies, framework migration, Git commit, push, or startup registration changes.
- Use isolated temporary configuration and a fake monitor for UI tests. Do not launch, reset, or count against the user's live data.
- Scope: gui.py; optional small ui_motion.py; one focused tests/test_gui_motion.py; AppCounter.exe; README.md only if useful. config.py only if a setting default actually requires it. Root agent owns design/plan docs.
- Rebuild AppCounter.exe because run.bat prefers it. Build sources/spec/work/dist on the same drive, using ignored build paths or an isolated staging directory.

## Review Focus

1. Rapid retargeted motion and closing widgets during animation: latest state wins; no Tk callback errors or leaked scheduled animation jobs.
2. Reduced motion: preference persists; system animation preference respected; final visual and data states identical without animation.
3. Refreshes: one process enumeration; retained row identities, selection/focus and scroll; no duplicate rows or stale counts after sorting/removal.
4. Native behavior: Ctrl+Tab/Shift+Ctrl+Tab, focus indicators, Space/Enter, disabled buttons and modal grab/Escape preserved.
5. Layout/scrolling: minimum window, normal and higher DPI, empty lists, repeated scroll and direction reversal; no scrolling of an unrelated view.

## Task 1: Motion and refresh behavior

**Files:** gui.py; optional ui_motion.py; tests/test_gui_motion.py.

- [x] Write focused failing unittest checks for animation cancellation/retargeting/reduced motion and incremental refresh (single enumeration; row/selection/focus retention).
- [x] Run `py -3.12 -m unittest discover -s tests -v` and capture the intended failures.
- [x] Implement native motion per spec. Retain ttk controls and keyboard behavior; use elapsed time, cancel previous same-target transitions, clean up on destroy.
- [x] Implement smooth Canvas list scrolling with immediate reverse response and respect reduced motion. Leave Treeview's native scrolling intact if it cannot benefit from fractional motion.
- [x] Make today's refresh incremental with a single process-name snapshot; preserve sorting/status semantics and do not change monitoring engine.
- [x] Add integration checks for rapid interactions, setting persistence, modal close mid-animation, keyboard navigation, empty data and minimum-window layout.
- [x] Run unittest suite, `py -3.12 -m py_compile gui.py main.py config.py monitor.py`, `git diff --check`.
- [x] Render the real Tk UI with isolated data. Save and inspect screenshots of all four pages, minimum-size layout and selected checkmark. Record actual validation and any untested state. Keep transient evidence in ignored build/.

## Task 2: Package and independent acceptance

**Files:** AppCounter.exe; optional README.md; ignored build evidence.

- [x] Build the executable with existing PyInstaller, onefile/windowed, icon.ico, keeping source/spec/work/dist on the same drive.
- [x] Copy the built executable to an isolated directory; supply isolated data with tray disabled; verify real packaged startup, tab switching/visible motion if feasible, and clean close. Never test the delivered exe against the personal JSON.
- [x] Replace root AppCounter.exe only after smoke validation. Keep build logs and screenshot evidence for reviewer.
- [x] Report changed files, commands/results, executable SHA256, performance measurements and unverified limitations.
- [x] Root agent assigns a fresh read-only reviewer to the complete candidate. Rework confirmed failures, at most three independent rounds; only latest PASS permits completion.

## Acceptance result

2026-12-03: independent round 1 found and reproduced a rapid-return tab-indicator defect and a timing-sensitive hover test. Both were corrected with regression evidence retained. Fresh round 2 returned PASS: 9/9 tests (27.291s), original tab repro, two-DPI layout, native keyboard/lifecycle/style-pool/scroll-isolation probes, and isolated EXE startup/clean close. Extracted packaged module bytecode matches candidate source. Packaged synthetic tab clicking did not exercise switching, so packaged visible tab motion remains unverified; source native Tk motion and tab interaction passed.

Personal JSON SHA256 unchanged. No new runtime dependency, commit, push, or startup registration modification.
