"""Read both pipes without deadlocks; cancel the entire process tree."""
import ctypes
import logging
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from .components import Cancelled
from .errors import VideoError


class WindowsJob:
    def __init__(self, process):
        from ctypes import wintypes as w
        class IO(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
        class BASIC(ctypes.Structure):
            _fields_ = [('PerProcessUserTimeLimit',ctypes.c_longlong),('PerJobUserTimeLimit',ctypes.c_longlong),('LimitFlags',w.DWORD),('MinimumWorkingSetSize',ctypes.c_size_t),('MaximumWorkingSetSize',ctypes.c_size_t),('ActiveProcessLimit',w.DWORD),('Affinity',ctypes.c_size_t),('PriorityClass',w.DWORD),('SchedulingClass',w.DWORD)]
        class EXTENDED(ctypes.Structure):
            _fields_ = [('BasicLimitInformation',BASIC),('IoInfo',IO),('ProcessMemoryLimit',ctypes.c_size_t),('JobMemoryLimit',ctypes.c_size_t),('PeakProcessMemoryUsed',ctypes.c_size_t),('PeakJobMemoryUsed',ctypes.c_size_t)]
        self.api = ctypes.WinDLL('kernel32',use_last_error=True)
        self.api.CreateJobObjectW.argtypes = [ctypes.c_void_p,w.LPCWSTR]
        self.api.CreateJobObjectW.restype = w.HANDLE
        self.api.SetInformationJobObject.argtypes = [w.HANDLE,ctypes.c_int,ctypes.c_void_p,w.DWORD]
        self.api.AssignProcessToJobObject.argtypes = [w.HANDLE,w.HANDLE]
        self.api.CloseHandle.argtypes = [w.HANDLE]
        self.handle = self.api.CreateJobObjectW(None,None)
        if not self.handle: raise ctypes.WinError(ctypes.get_last_error())
        limits = EXTENDED()
        limits.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
        if not self.api.SetInformationJobObject(self.handle,9,ctypes.byref(limits),ctypes.sizeof(limits)) or not self.api.AssignProcessToJobObject(self.handle,w.HANDLE(process._handle)):
            self.close()
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


def run_process(args: list[str], cancel: threading.Event, on_line=None, timeout: float | None = None) -> str:
    if cancel.is_set(): raise Cancelled()
    process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, encoding='utf-8', errors='replace', bufsize=1,
        creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if sys.platform == 'win32' else 0,
        start_new_session=sys.platform != 'win32')
    job = None
    lines = queue.Queue()
    output, errors = [], []
    def reader(stream, channel):
        try:
            for line in stream:
                lines.put((channel,line.rstrip('\r\n')))
        finally:
            stream.close()
            lines.put((channel,None))
    def stop():
        if job:
            job.close()
        elif sys.platform == 'win32':
            subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW,timeout=10)
        else:
            try: os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError: pass
        try: process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    try:
        if sys.platform == 'win32': job = WindowsJob(process)
        threads = [threading.Thread(target=reader,args=(process.stdout,'out'),daemon=True),
                   threading.Thread(target=reader,args=(process.stderr,'err'),daemon=True)]
        for thread in threads: thread.start()
        started = time.monotonic()
        closed = 0
        size = 0
        while closed < 2:
            if cancel.is_set(): raise Cancelled()
            if timeout and time.monotonic() - started > timeout:
                raise VideoError('Не удалось получить ответ. Проверьте интернет и попробуйте ещё раз.')
            try: channel,line = lines.get(timeout=.1)
            except queue.Empty: continue
            if line is None:
                closed += 1
            elif channel == 'out':
                if on_line: on_line(line)
                else:
                    size += len(line)
                    if size > 16 * 1024 * 1024: raise VideoError('Слишком большой ответ сайта')
                    output.append(line)
            else:
                errors.append(line)
                errors = errors[-30:]
                # Don't record URLs, credentials or cookies in diagnostic logs.
        code = process.wait(timeout=10)
        if cancel.is_set(): raise Cancelled()
        if code:
            details = '\n'.join(errors)[-4000:]
            raise VideoError('Не удалось скачать видео. Проверьте ссылку и попробуйте ещё раз.',details)
        return '\n'.join(output)
    except BaseException:
        stop()
        raise
    finally:
        if job: job.close()
        elif sys.platform != 'win32':
            try: os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError: pass
        for stream in (process.stdout,process.stderr):
            if stream and not stream.closed and process.poll() is not None:
                try: stream.close()
                except OSError: pass
