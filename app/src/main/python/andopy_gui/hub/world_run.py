"""Runs a world of the hub's, as "andopy run" does (worlds.Run starts it): python world_run.py PROGRAM [ARGS]."""
import os
import runpy
import sys
import traceback


def main():
    sys.argv = sys.argv[1:]
    path = sys.argv[0]
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [os.path.dirname(path)] + [p for p in sys.path if os.path.abspath(p or ".") != here]
    os.chdir(os.path.dirname(path))
    if os.environ.get("ANDOPY_BACKEND") == "desktop":
        try:
            import andopy_pc                             # (from a checkout, it's this that finds Andopy's packages)
            andopy_pc.setup()
        except ImportError:
            pass
    try:
        runpy.run_path(path, run_name="__main__")
    except Exception as e:
        t = e.__traceback__
        while t is not None and t.tb_frame.f_code.co_filename != path:      # (its own lines, not these)
            t = t.tb_next
        traceback.print_exception(type(e), e, t or e.__traceback__)
        wrong = os.environ.get("ANDOPY_WORLD_WRONG")
        if wrong:                                        # (whole: on a console its long lines are broken)
            with open(wrong, "w", encoding="utf-8") as f:
                traceback.print_exception(type(e), e, t or e.__traceback__, file=f)
        sys.exit(1)


if __name__ == "__main__":
    main()
