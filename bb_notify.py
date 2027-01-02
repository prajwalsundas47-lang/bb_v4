import threading

_listeners = []

def register(cb):
    _listeners.append(cb)

def notify(msg):
    for cb in list(_listeners):
        try:
            cb(msg)
        except Exception:
            pass




def in_background(job):
    """Run job on a thread. A thread that used Java must detach before it
    ends, or Android closes the whole app."""
    def work():
        try:
            job()
        finally:
            try:
                import jnius
                jnius.detach()
            except ImportError:
                pass

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    return thread
