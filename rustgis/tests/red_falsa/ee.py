"""Earth Engine simulado para las pruebas: cualquier encadenamiento devuelve el mismo objeto."""


class _Objeto:
    def __getattr__(self, nombre):
        if nombre.startswith("__"):
            raise AttributeError(nombre)
        return lambda *a, **k: self

    def getInfo(self):
        return 3

    def getDownloadURL(self, parametros):
        return "https://earthengine.googleapis.com/v1/projects/prueba/thumbnails/x:getPixels"


def Initialize(project=None):
    pass


def Image(*a):
    return _Objeto()


ImageCollection = Image
FeatureCollection = Image
Feature = Image
Geometry = _Objeto()
Filter = _Objeto()
Reducer = _Objeto()
