import os
_d = os.environ.get("BR_CHILD_DIR")
if _d:
    try:
        import brfork
        brfork.child_mode(_d)
    except Exception as e:
        import sys
        print("sitecustomize brfork failed", e, file=sys.stderr)
