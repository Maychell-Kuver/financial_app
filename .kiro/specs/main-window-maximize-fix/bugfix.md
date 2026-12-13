# Bugfix Requirements Document

## Introduction

Since the filtered total was added to the expenses filter bar (ui 0.36.0), the main window no longer opens maximized. On a 2560×1032 screen (device pixel ratio 1.0) it opens at about 1388×639, roughly half the screen, although `isMaximized()` still returns True. Hiding the total label makes the same window open at 2560×1009.

The total label (for example `Total: R$ 3.728,39 (Pendente R$ 2.673,70 · Pago R$ 1.054,69)`, about 420 px) sits on the same row as the four filter combos and the result summary. A QLabel without word wrap cannot shrink below its text width, so the bar's minimum width rises from 945 px to 1370 px and the window's from 1198 px to 1388 px. The rise happens during `show`, after `showMaximized()` has started, so Qt enlarges the window to the new minimum, and that resize cancels the maximized geometry on Windows.

The regression test added afterwards (`tests/ui/test_main_window_size.py`) did not catch the bug. The offscreen platform ignores the minimum size during maximize, and the empty test database produces the short text `Total: R$ 0,00`.

Impact: every user sees a small window at startup and has to maximize it by hand.

Fix chosen by the user: move the result summary, the total and the "Limpar filtros" link to a second row of the filter bar, so the bar's minimum width no longer depends on the total text.

## Bug Analysis

### Current Behavior (Defect)

1.1 WHEN the main window is shown with `showMaximized()` on Windows and the total label holds the month's total with its status breakdown THEN the system opens the window at its minimum size (about 1388×639 on a 2560×1032 screen) instead of filling the available screen area.

1.2 WHEN the total label text gets longer (more statuses or larger amounts) THEN the system raises the minimum width of the filter bar and of the main window by the same number of pixels, because the label is on the same row as the combos and the summary and cannot shrink.

1.3 WHEN the window size regression test runs on the offscreen platform with an empty database THEN the system passes although the bug is present, because neither the minimum width growth nor a long total text is exercised.

### Expected Behavior (Correct)

2.1 WHEN the main window is shown with `showMaximized()` THEN the system SHALL fill the available screen area, whatever the length of the total text.

2.2 WHEN the total label text gets longer THEN the system SHALL keep the filter bar's minimum width unchanged, by showing the result summary, the total and the "Limpar filtros" link on a second row below the filter combos.

2.3 WHEN the window size regression tests run THEN the system SHALL fail them if a long total text raises the filter bar's or the main window's minimum width, or makes the window's minimum width exceed the available screen width.

### Unchanged Behavior (Regression Prevention)

3.1 WHEN a filter is chosen, cleared or the month changes THEN the system SHALL CONTINUE TO show "Mostrando X de Y gastos" (or the "Nenhum gasto..." message) in the summary label and the total with its status breakdown in the total label, with the same texts as today.

3.2 WHEN no filter is active THEN the system SHALL CONTINUE TO hide the "Limpar filtros" link, and SHALL CONTINUE TO show it while a filter is active.

3.3 WHEN the user picks a value in any of the four combos THEN the system SHALL CONTINUE TO emit `filter_changed` with the same `ExpenseFilter`, and `set_options` SHALL CONTINUE TO not emit.

3.4 WHEN the main window is shown on the offscreen platform THEN the system SHALL CONTINUE TO open maximized and no larger than the available screen.

3.5 WHEN the existing ui and desktop tests run THEN the system SHALL CONTINUE TO pass without deleted or weakened assertions.
