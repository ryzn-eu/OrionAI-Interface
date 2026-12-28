"""One-way, per-user activation. No file contents or arguments on the command line."""
import json, os, re, socket, stat, subprocess, threading, time
def show(source="Desktop", *, paths=(), text="", name="", anchor=None, toggle=True):
    if os.getuid()==0: raise PermissionError("Apri Orion AI nella tua sessione utente.")
    data=dict(source=source,origin=os.getpid(),sent=time.monotonic(),paths=[str(p) for p in list(paths)[:6]],text=str(text)[:16000],
              name=str(name)[:160],anchor=anchor,toggle=toggle)
    packet=json.dumps(data,ensure_ascii=False).encode()
    # Deliver directly when this user's panel is already listening on this display.
    run=os.getenv('XDG_RUNTIME_DIR','')
    if os.path.isabs(run):
        try:
            st=os.lstat(run)
            if stat.S_ISDIR(st.st_mode) and st.st_uid==os.getuid() and not st.st_mode & 0o077:
                name='orion-ai-'+re.sub('[^0-9a-z]','',os.getenv('DISPLAY','wayland'))[:20]
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                    client.settimeout(.12)
                    client.connect(os.path.join(run,name))
                    client.sendall(packet+b'\n')
                    return
        except OSError:
            pass
    proc=subprocess.Popen(["/usr/bin/orion-ai","--context"],stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    def deliver():
        try:
            with proc.stdin as stream:stream.write(packet)
        except OSError:pass
        proc.wait()
    threading.Thread(target=deliver,daemon=True).start()
