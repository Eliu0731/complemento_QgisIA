from unittest.mock import MagicMock
NULL = object()
class QgsProcessingFeedback: pass
class QgsSettings:
    _d = {}
    def value(self, k, default=None, type=None): return QgsSettings._d.get(k, default)
    def setValue(self, k, v): QgsSettings._d[k] = v
    def remove(self, k):
        for key in [x for x in QgsSettings._d if x == k or x.startswith(k + "/")]: del QgsSettings._d[key]
def __getattr__(name):
    if name.startswith("__"): raise AttributeError(name)
    return MagicMock(name=name)
