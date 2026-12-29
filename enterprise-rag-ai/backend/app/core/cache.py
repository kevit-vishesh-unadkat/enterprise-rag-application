"""Bounded process-local TTL cache; single-flight misses. No raw keys exported."""
from collections import OrderedDict
from threading import RLock
from concurrent.futures import Future
from time import monotonic
from hashlib import sha256
from copy import deepcopy

class TTLCache:
    def __init__(self):
        self._lock=RLock()
        self._data=OrderedDict()
        self._pending={}
        self._epoch=0
    def clear(self):
        with self._lock:
            self._data.clear();self._epoch+=1
    def get_or_compute(self,key,ttl,size,fn):
        if not size:return fn(),False
        key=sha256(repr(key).encode()).digest()
        with self._lock:
            now=monotonic()
            existing=self._data.pop(key,None)
            if existing and existing[0]>now:
                self._data[key]=existing
                return deepcopy(existing[1]),True
            epoch=self._epoch
            pending_key=(epoch,key)
            future=self._pending.get(pending_key)
            owner=future is None
            if owner:
                future=Future();self._pending[pending_key]=future
        if not owner:return deepcopy(future.result()),True
        try:
            value=fn()
            with self._lock:
                if epoch==self._epoch:
                    self._data[key]=(monotonic()+ttl,deepcopy(value))
                    while len(self._data)>size:self._data.popitem(last=False)
            future.set_result(deepcopy(value))
            return value,False
        except BaseException as exc:
            future.set_exception(exc);raise
        finally:
            with self._lock:self._pending.pop(pending_key,None)

embeddings=TTLCache()
def invalidate():embeddings.clear()
