"""Trusted host integration entry point; no default backend or public listener.
An operator-reviewed production backend must attach the work-completion hook to
its existing authoritative manager transaction before any admission is enabled.
"""
import fcntl
import os
import socket
import socketserver
import stat
import threading
from pathlib import Path
from evidence import trusted
from native_manager import NativeManager
from native_v6 import manager_ingress, SOCKET
from github_release import HOST
from snap import need

class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            manager_ingress(self.request,self.server.frontend_uid,self.server.manager.dispatch)
        except Exception:
            # Never expose tracebacks, credentials or proof source to the socket.
            return

class Server(socketserver.ThreadingMixIn,socketserver.UnixStreamServer):
    daemon_threads=True
    request_queue_size=16

    def __init__(self,path,manager,frontend_uid):
        self.manager=manager
        self.frontend_uid=frontend_uid
        self.capacity=threading.BoundedSemaphore(8)
        super().__init__(path,Handler)

    def process_request(self,request,address):
        if not self.capacity.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try: super().process_request(request,address)
        except BaseException:
            self.capacity.release()
            raise

    def process_request_thread(self,request,address):
        try: super().process_request_thread(request,address)
        finally: self.capacity.release()

    def handle_error(self,*_):
        return

def serve(manager,frontend_uid,frontend_gid,stop_event):
    need(isinstance(manager,NativeManager) and os.geteuid()==0
         and socket.gethostname().split(".")[0]==HOST,"AUTHORIZED_NETCUP_MANAGER_REQUIRED")
    need(type(frontend_uid) is int and frontend_uid>0 and
         type(frontend_gid) is int and frontend_gid>0,"FRONTEND_PEER_REQUIRED")
    path=Path(SOCKET)
    trusted(path.parent,directory=True)
    need(not path.exists() and not path.is_symlink(),"STALE_SOCKET_RECONCILE")
    # Existing authoritative backend must prove that the hooks have been attached
    # and its admission/preflight gates are active; no fixture/default authority.
    need(manager.backend.attach_construction_hooks(manager) is True,"HOOK_ATTACHMENT_UNVERIFIED")
    previous_umask=os.umask(0o077)
    try: server=Server(str(path),manager,frontend_uid)
    finally: os.umask(previous_umask)
    inode=path.lstat().st_ino
    try:
        os.chown(path,0,frontend_gid)
        os.chmod(path,0o660)
        def schedule():
            try: manager.run(stop_event)
            finally: stop_event.set()
        scheduler=threading.Thread(target=schedule,name="spinal-construction-closing",daemon=True)
        scheduler.start()
        server.timeout=0.5
        while not stop_event.is_set():
            server.handle_request()
    finally:
        stop_event.set()
        server.server_close()
        if path.exists() and path.lstat().st_ino==inode and stat.S_ISSOCK(path.lstat().st_mode):
            path.unlink()
