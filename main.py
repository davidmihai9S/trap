"""Entry point used by the Android build (Buildozer needs a main.py).

On Windows/Linux/macOS you can run either this file or trap_legofan_family.py.
If the game fails with an error, the error is shown on screen (so it can be
reported with a screenshot) and saved to crash.txt instead of the app just
closing.
"""
import os
import sys
import traceback


def _save_crash(report):
    folder = os.environ.get("ANDROID_PRIVATE") or os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(folder, "crash.txt"), "w", encoding="utf-8") as f:
            f.write(report)
    except Exception:
        pass


def _show_crash(report):
    try:
        import pygame
        pygame.init()
        win = pygame.display.get_surface() or pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        w, h = win.get_size()
        font = pygame.font.Font(None, max(18, h // 28))
        lines = ["The game hit an error. Please send a screenshot of this screen.", ""]
        for line in report.strip().splitlines()[-14:]:
            while len(line) > 90:
                lines.append(line[:90]); line = "    " + line[90:]
            lines.append(line)
        lines += ["", "Tap or press a key to close."]
        win.fill((20, 10, 14))
        y = 20
        for i, line in enumerate(lines):
            win.blit(font.render(line, True, (255, 210, 40) if i == 0 else (235, 235, 235)), (20, y))
            y += font.get_linesize()
        pygame.display.flip()
        clock = pygame.time.Clock()
        while True:
            for e in pygame.event.get():
                if e.type in (pygame.QUIT, pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                    return
            clock.tick(20)
    except Exception:
        pass


try:
    from trap_legofan_family import main
    main()
except SystemExit:
    raise
except BaseException:
    report = traceback.format_exc()
    print(report, file=sys.stderr)
    _save_crash(report)
    _show_crash(report)
    raise
