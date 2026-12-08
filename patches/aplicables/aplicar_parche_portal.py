# -*- coding: utf-8 -*-
"""Parche para qgis_claude_agent: anade portal_geoestadistico (Portal Geoestadistico de la ONE, Republica Dominicana: indicadores unidos a limites y capas del GeoNode).

Se aplica sobre TU version instalada sin sustituir archivos: crea portalone.py e inserta el codigo nuevo en
webtools.py, agent.py y catalog.json por anclajes. Antes de escribir comprueba TODOS los anclajes y, si falta
alguno, no cambia nada y lo explica. Copia de seguridad en _backup_v<version>_pre_portal/. Idempotente.

Uso en QGIS: Complementos > Consola de Python > Mostrar editor > abrir este archivo > Ejecutar.
Despues recarga el plugin (Plugin Reloader) o reinicia QGIS. Prueba sin escribir: aplicar(escribir=False).
"""
import base64
import json
import os
import re
import shutil
import zlib

DATA = {
    "mod": (
        "eNrNXOtz20aS/66/AoetsoCYoih5k80xoVM+W/b61q+1nNu7oxkURAwpRCDAAKAe4fF/v1/3vEFSsvfy4VwlCxjM9PTM9Lt7FIbh"
        "h6pu0yJ4JSrRtGmWN20+rYJMBEUavH93pp4+iuXqosinafCiWuQlHso0iJq8xPelKDNRTvO0oc5/f/X6PO4fHJwVwVKCjpZF2qaz"
        "ql6kwdydJlXAn599ePYmDhoRpMvqLg0EoFYN3uvrfJrjSc6Nh7uAppwW6bUYHgTBUbAqg3AOiFVNsLK0RSdnHU0YRM8+vA4+np1/"
        "iodBXmaYNatq0fSCLF+IssmrUjRB1Iq6zgElr3pBWlb43Ijbqt/vx5izFnOAq6vmBz0ndutdhQmnFT+fA1NRD4NpusQmYI3zOp1h"
        "JgAu8kXeYobTwcng+HRwegLIebOgGdJaoMeyrlrAz1K0XOf0f5MWq4ynxgYG/3h53j/4ubS40z6tSuxV0Kx4Rt5FNQ2NEEWQZ2gs"
        "gkUuFhd1FZjVpUUPOC+q4DKdCuooj6h/EIbhQb6gt2DaXOvHy3ZR6Oe80k+/NlWpn2uhn1psp35egUCwPTiO9GBWV4tgVRdFftFf"
        "pjWQ153qAlSDbgcHdESjILxs22UzPD6WSHmkUh2ly7yPs+rPq4t+Vh3j9fj6JDx4dfb+waF4dYaGB2+ffUhev8Cw02D3vz/RGSrq"
        "tZwAssSOdagNwP4zef7+zTnAfT/YDWxaFatFibNepLf5Ar8BdplfV21aEzE5J1td1EIf68HHs+fvP744T2iGf/uvT2c0xcnpIBkM"
        "+OcAlJF8ePbqjBYy0A3U+eXZs08/f+T+/MF+MWC+tWCeP3v+17PkHJO9e0Hfvgu+CZ58hw8vXr9NsL29gB4+vX57Jp/ef/rr2UeC"
        "0QtOe8ET7va31+9oP9dqyDAILUOFFgC1gySXuo1BoXGaggWIPMPNwUHCCBE0vByA15smkELqrK6rOjq7nYplC76NSQQEAViuQcc/"
        "BUf/53/Bqs0LsGImmoNMzIISMgui4bZVU9EjEHPIu09d0iL/XUThu5d/e4GFQVLwmCCfyQF5A0Bt8A4kCAICA4RhHLvwwrD/a5WX"
        "0TSAkAymIIhAA6CB7nRg3guI33IeTeO4X1Q3oo4krFq0q7rEr36zuojqcPxLevT74OhfJ4+BUxjgP15IH+jlS4w5kCtMMSotkitx"
        "5y5UARvnZRstY0Jk2c+bLJ/nbRTLRSwZ2SUhS3MuC3yqw+hz9jjGXHbn5OjgX2iZEzXrNJ1eimQu2gjzUuebEe2OmhyCbIFdkXTQ"
        "V73kIgGKv6ZlFkQYFgAFEjx9+i/CXEf8fTyYBD8GHmFL0M7auN/JxF0u4eBhuFwpDK8hksUWohLDMXpMgO8OfNRA74C4Rc2yKm/q"
        "dBkt07uiSjMFFaL476u8TUnYSIGwvhQgyboXXFQZkJlV0Bj1hiV8Rxr9AFlV/p66/AJ1A7yDdnVdBeIWLNknWa83E+oUgrKcCo0E"
        "6cVpG/MOh3LekM5YfZbthIfbajeXRmAvVDsfnoYS0+aAp3VXTE9fZJ9mNZ2KpkEncMvLFARmYfLmpTlozhUDxGZ2/AKD07mQk4Rn"
        "WxuDh+uquM4rEriCAGgedI5GYT2W6/NIQ31S58Z6LCE9yDTeC24u03YUwqxYrkjxhFpe1HdbdEej+gSrkfzB3wXLtOA/iDZ4eXZY"
        "U+bLpSAxYVj7c2N42rT9OP7l6eTxU91uhBBtB5Yaj4cn3w0mhvv37+sstJZbWdl9+/fz9++IePOsCqI1LXgTh8HjAAOGwVphuQnp"
        "WDXKUtj1aaf/IPn888c3UjKvEqk1ccZN5AstMiYeB+Gx6fATm57tiHY+1JyXtLUQe0a2lwL98+kR9XFHPwJ3zUeisVAWYF8fyCxc"
        "A87mGF+O19LS2OzGYCFgokCoR8B0NwyzhOM1SWLqB8Bq2P2IGeu2+UrwduCuCR7l5ejEzlKLaVVnPEUvWMDYFHWSZ40rJGHmgXbv"
        "nVJB2b0gJSoscMsaBPox9Moj+bEZET2GPaVNiQVojgXUAqmqBQksC8YTyoBkdw5724i2S1ZkaBJxsOF5eqx7/bSE2EkaGACjk8HA"
        "7szNDPx9B9coXUBxXFxUt7wpML9/K/RTtSpb9QyhUbejgdaAUvGDuWerosCeTC9Joz87+m+p05PJ46Hz9vmIlbyeTvH88B4mD9/B"
        "joBmIReGPAgwumZt9IQYE3UKK3VeSW8B1nAJC2QIX+U6Z08vqbMYjK0MsDpdNDjkMeQ4+2yCxBBszhAaMArhGhE9Udtpf9AfyNZa"
        "/EayklpfifalIENEyE+0kHdYSOMsKu4d+GZ1FFarFgr6JRMNgUmXS/JQyTQ8Zk5jYE3dECzqcPbh/NXwz09Ovwvjid5nOhm7Uzc4"
        "iV5Amp6WM4OYbqNrST7XRD7Ue2J6y4X3MS884CgK6SvmAa3fbHrrBj8CP+Wm50xs7BjQwXAvJHxMZnkBNa9kORpiZyxRzj2j6TMG"
        "EvXzszOUCW3/UP78Gv78rRrPDXp8hxVAFg17vsfVTfMTMZ/x6SIJ+A8T/I7nDoec/WxHEzu6wLeliEvZYPfsLJfHHAuIOvfgSTft"
        "/bzzBj3Y6XaRykvJNVmq2QLkSUQkyYUoKG+JhGiWoWsEdbDIW22CERvnWSg7kMHqm0SIPbR5CVtSN2BCfZBrrydBQfCjHdPDxGck"
        "OGTtqqjwHTNLWwrezxRWwpR4NlbCRBsOncE4AgoGUU8PgGl9YDxcG3hb7ljZkmQC6jHD48MYTOFSF5AVtEIJo1wtRF0l5lOCrWpW"
        "BdllndEqqJVVzmjbFmvXjQ3SztB02q7I8ZODWdkoADMxvUwTzIfZE9ONtgP68jpv3H2BWTbYPpFlRVrIOxTb+NCG2LCWsyinNUmb"
        "CiIcAScJauzMv/H4HASl9BkZQskybS+bbWdlbbgPanUYHH6C8RQ8Dc5XF/Cw0sMNAlXg0jav2WFJ64uqCFppYFlfhCzuPYzK06pw"
        "APM08LlJi6uIVBKkdQsWLRyOJVajT8Qz3EUu0meebb6jrorzhgfdGM4WrykYobv2UM/IThKBpxe5/9PLvMhqUYY7gPMC+zAmsLIU"
        "ZMNWCw0d++AnMRn3TwNl38h1xx44seU4sVbTu9XFRW0eBPeYCNh2IY1rCG0id6vzjY17iYM8F56Fz9F3LKXTymJVDgLB4Sf23Sts"
        "wYFrPCWQ8ftMMF/vKJNjBHvjkTI1RmxnPFImxgj2xXNojAvEdhB+Mkay1B00Fy2pceMfIEtpITXGRAIo8shNtBd+NX5J++haTFvW"
        "AhGQiDm8JyPWP8CsAuMrHxxrJ1O3rKYcUzTuouuRh8oS+gS7x4h+15XbcihBOH4IaL3QosHavWRKgpjSoiBfMfpp+Pnm8TD+iSyj"
        "p5+bb6LxLz9+biaPYzz/eOx/1pEjxm7IRL7YqC28WTTJqs6Npfv/wH5dNWlwiJ2lfR+W3O2wh/BVIH7tG0NWhuCNBWv8IuJzrBUS"
        "+x9vz9+IOXTpaPBoCteCTbgn33/7l0fZMn8LGKO/PJrJo3rOdvzJ4JHyXyD25+J4Wc7hxNyRW7LWK9s8ato7KKRHCDOKD/mtKD6S"
        "uYopYDiN1qDvjU/cPqkaz8SXwduyzI/lfJkxI3MXX2DGZE7gRykXhZfWJ3bCtKDBqltK9iwCjkaydK0gdHjAxIEstPBU1PgujL/A"
        "BFpeQRuqgXjuak1aPToAg73mUaYVcVuIh5QwWBs2CBlFu4I2lFbpI4XTYFYR7Qvh6F27wBSwIsyUsZl0PHwy2LIebCwdOONFQsmR"
        "oWvzWc5xOF8+o4+2OFk8411N1TWW0iK9qFMyK8ZXni4gsrhiQaWQRkj0hlx6TRHdOa/UjF3k2XRS5pQlLvGguWTPFltJ3CZHqDac"
        "RrWqpyKxX9zF7TN6GpHW08uEAsWIcND/PdICNYVgc1FkTU+m3UYn31q18amCYQXpjlSc2i6VQdI2KF4vkEkCvUEXiPoHUiqSyIKl"
        "gOxCfsjog7a6gtUGiudwOs8dq1C758TIfjtD3M14yEhK/m0QaBHZLreE+1oIizQv9bzKhpRrRmi9ZxMYcrKGkxjaLvHGyL473RzZ"
        "IfZMAx5rIFFwDZTQC0znWMVyZoSyQuhkOLHIXKZkRjL2jwkl/E/4bUuaIuJlU38CyC9yG+MHZBDvISYBh0dPuoM56cMqEijEmJ16"
        "neztRbhRr+hUYmZOWYOQ2zKI/dkz47Af8XvP8z9gKpotk4JNnkJMrergFJgGqoAyHKMiXVxkaXALmXHLR3yL3Ijv9Y9vx6cTXskt"
        "YSchaOrSmR1oLwo9NnR2yQ5XIbOBSUSNDwm7Q/gMWi8j6w1lfSjaHNvQ0qd+f0OZjsYw0SyfI2NF3pRMccsEuMlkdxwKBw1uTtu2"
        "Joaiz0q+QpZerJAi2BKM0nB1JCPnhxQVSUDwD6nRUXgKvnJkCET80Dxu373zddiH5/kS/f58a8dUbH+fplcZGhbplPqazuYs2XlG"
        "uRQyUWCxo5rACTPr/E7clwIzvi/IAaBOlIM+osUAR4SbtPoDfEgdiQ0pOjabj+1ARxxIEUHJOQNfNllsuVEYTeWaEpz+pNwjpffW"
        "2kbgea0tzK8y06GpmKQONfcOgn3/Qk3ipKWNZJXIQG2IQlKJwp/8SWf3HEnsUEuoNdtmtzpTNqTNC2yx5wunIoYoxRYmUJ1Ls2p0"
        "QQkcnRRFPSW+kRH9sA9PIsHjOo9uvoLtuiG7fNF8Schu/8osGzRbFq8JN8xQwBSpJEMn0uBkFfYFGhx8F156VYUMFtse+x2dMEhO"
        "Bu4oiSFjdxQBQHg1n+uY00JJeZCdMZLQR/o9fh/Pp0cf2GdsoarP9KqStIPNHoS4lkduhk678sI5w+f5B3Qw9wmAbE+QM/uKGKfd"
        "nczujrfybPfKfYvRGoWmJGU344aa+jGWSC7inci6OxHvsyclA5qsn89+9zAPjfCYR4P4CtZRyDCoDkkKino7Y9YbD1+d4tuSFi9z"
        "snJ1/QsxEGl0uOFVTTqc/OiKHmYruB7kgx/WeXaIiKasTdNFdTiQQ6IW6HplHlDUM0vUZlOajOgdWRklMePN5otETtrZta/csX8+"
        "P/BRlwvuEzWVETU1fHzfGsd2f0mWAN12Biu3GEZJXqfuwmj2a7YCaMZtlc10J2sO3BAOoCW6xMcU5ThYysocBmyLnrbFG7kWkCB1"
        "tVpGJ/HWZ8KZdW/JmpfjoYAZSzOX8DVCLyFdW1re9jpQVNHvYOfiMhxeoOrMDU4ogY7Gihoma/C9SglyVU+HlFSNEGHbk/3i2ESC"
        "t/tdVFXh0NweWyFkNuI4gsLzN0ontLC+rkWicIZIk0zm9lMuL+Qifa9ZVpqPqpU2mgQhfvlCixb/R6XuKI8JZmCRklAQknhcaW6i"
        "IUkeV9rbNGS1X5ewaFciPxhJE5CGmbAn25SAhU5KH8iOV52iIrlY6Rlc5i2zYuZPTPNd8TFeyfB+B6xXJUQwqPYMY5AHjeiV5z1x"
        "ZIuUrRSSKHCCMsnbqO1Qb1bGqgYSrM9QlQwZOT5EEfHpIUy/w3NUKJPz9Hb1qwA8ZFoiiVZQyQJgW+L8g7XcqEI4z7RYRVc5BiXb"
        "NOcLcb0SQMzKYgovW3EcbzBiu8aM7EPSBhVnDWFkcTTWiWRMLxHVLHe4Fzcp6JZ3O1KL3etGAB0qC9xBQi5xUK8tt2xfqZOxC4PD"
        "NQBtDimSTBnssmXPKHAMx2Egy0t0dAJp/mx8qCLMkw0rNmqBkptQaZRHRo7kUSsemaV7UkQ29qhwvIEcaVfLQsQ6cSI/Wh8lZ9/G"
        "JgD0zt7QtLKzvwesbYhdbuKtUjBZh4ZII3HBwhq3QH9sTZ+JZsCFw4A3fGhoUbbpxDYywyw6fMiNN0082ZWTYxy2dcYXoqZBK8mr"
        "XjTnLrY498smb9IFzoGiXOb4HVB7ERoPT7+dbOu3XZR4uL5pFPk1VKPICod4+HBNQC2dHfaDZ8V8BWmgUh4kHSR+m7CjkLOmv1pS"
        "AFWflsWUF2q7S/4cM/7UkfQuhrvCTXZR8otqbe6M9CJ10VMd/KSEbNuKTLJ+cWNLtTR+2B4hm4giLIjRRfVYKinpGmcs2iPWlyhp"
        "JElbMhMwr/X4MdeYagES69jUlRDLBCY7Ym4KY6rSJVFiBe65oBBvxpEmisxyFp8isyhkR3ZpCTlLihZ3WjAje1C6hFqFeY2VakQf"
        "u/Nsg5nFjPXEEx1S81auv3KbHrNxt1XC3LmtPWvCQiK3HAO7jeQAlpYjp+Y7fugQ/P3XiEE8DSimKOfCSZwyx9N8UEz0648yHvia"
        "hEDJD+pCcOuEw/LFaq7KbrEy6NnRn79XB9h8cXG+DoPurr5vHiy9N6OdenuT0JQl9wlNp8Us3ry9RlheIj9hy1Sal9rvojUrClXx"
        "VL6t1CTSV8NAVLQUzUhfPbHk+zNuZYEpU9by9goG71+q76HwR7kaHRVk5Z0JupviXouinPd1ilxS2bEOIn2lZYz0Ee5zON4ZCKBN"
        "L4p0bY0GjvSyZjjsaUHWI08RNsuGysxmlWWXCtW3XKBJmgoiUsD8zjqEaVSrIU/W/HTJQG2YMmeB/B1OrGPX2SmUoeZwZjYhsbLF"
        "B/5smxhlGOruAAUTiLmVQQpreiwDDBPfAuDD27hYbUXfUT0TDaQAWFZa4IGv9PUZaQXg3k2mCJBySjAb2HBdY3QJyo68tZw+uJZ4"
        "z75kOiSjsN04wkweMZXLrJY9DsqzZdfjH0iGgXVn9cSeAa8OSc9gcHko4kt263zKhTpzrhQY2bFjBdSqdcaVM1P/o5X2rr3JnEXu"
        "2h6HPz3IXskOtyhxaLpBU2B63iq3Ly9jbeN4akU2dDWXRcM0K7ln683G81vlqiVKEyWkzVv3rhG+SRfS7gt8QQKhcqPkCnZsUPcT"
        "V4Eq+/PoxIVBRIcVuiujIVS0u954Jrk8CDI6ynYsV9U5atARVXKfdE0yZ8CYoUyIx9Gws0RrthMGLfdHRpiXpU7q6AT3QZ07ejYx"
        "klI5D4TfNK3nKV9EVVVFKna8oNoRvlWCk6JrsE4wi7K35GXn0kjAzIv0rqrjhwvKdqyUF+rtuP2CNyktKWrL3oSSlfcqeiXu1CAS"
        "YlqXDB+6EWLDWCihAnGtXUAbV52omil95zHiS48VqpLUVHDtgmdTXH5kG+tQ2ZCH0qQSv+J6YMG3dHANN+AHuokb0yOy49J8G7X1"
        "SugYGsHs4aPKa/ccf4jYGxvCsk2iatd5gZIVEg7XHCFiowJd7UlJHswphIieuOtoHTjUzwn+ri/g0QSEgE+VSkLBTyQIm2Sdb0Kf"
        "OH16JQj9NMsiF7RjomOdJu8rsSOEPbNC7oUSzmuv6lMfCFVvsJ5wwxg7VBWLQuU1QAddq+DadeyUwyupObkv0aV1FJejrv+Jma/U"
        "zFcxOPZaRg56cn6j/7Stv7kPEwgZWdjbJPkcpiE9UfSLdNg33yDI53QA5IRlasKXiEuOwZGI2cj6e8gaFSyPdbicFEyiSsKaSD/0"
        "/DNJkQFOsrpajrim2Fpuz5BMgxkmvTquJUz5bVkV0BKlCdwEUaXsNw7foLBQXvcu6aoG3c3IEMpxDDWLh3PvvlHRHoPNkABRfp2y"
        "6QvxO27dSsMP6ORzdbk/IuFm8WlkmLpiK5FYmV4ogU11TZAejD59o9uHJDNkDxu7v0tI8ZHlIGzkYEhang+Z1SRX8UoNqo6Y1YLt"
        "L80SYh0yjBGlpgckZuYmMsIWiRNhl7UjalucmxDYBhoz8xQatYqaq0Z9tTZnJWpcra3bfrYP36El4Db06pgI8uJfROWeLG17ziXA"
        "TjyeLzq7VlRubDTeoa71xHsrGY74h3EYX03cci3axkT+vYLQphblkzQLLOZXsSlHlXeWKJ7eNXnsstXx8lBlsuXZbtuIungf+Zgo"
        "49jT4tvXUea8xtxrIi0RrT+1mo+VBdFJ7PAERCBamFIkPhJlG3tGiyg7cSBFXds2hpHbZg0wERrldvAKx/NJR+LNzanxSeqdJVDK"
        "rahatvRIzWpiVYktLHzJym5gilE0H3PUSyNKzxLMkWl7qp+cLLaCzjee5Nb3gorp43d4rlaA8KbxplZX1pq06HTmki4yMhXsnYRG"
        "cECQcs+evP7BDYZzQ+ybvvvQgUf5CrrKm1AXDY1SsdghteGU01AWxFY31WU8/N6GUhTuzmVbQndscU20MMsUQEaN6E0N9cqHzU4x"
        "GKUWiqqcJ/ibGsqhd/x45bAoLuca9K4jeY+W3OjCiq/2lTfSOnScTtdztt7lxYrcurzqnyOEUc5fv1dW1Q1asaD+DaILMFHQTbar"
        "u9/dUmGFYueOOLhozEuWfi7dmqOO62xDPsdMiaJk7fWBpan8mBs1e3UTSXCB9oF6yltLpNtjcmMJl8WF2lKXFyru81ML5Gvtcu5f"
        "Ev81AM6pSKtMFK5rqtE3crNTQWlmo01R/gmBsjM7y5Udsdxw2/Xz3D7V3nNcQFX5Si0qYaj9R/u6/ccqelu+ov++PcK/3AECof6c"
        "rDR/eAIxWgRpE0V0kRfeIsbSmSH3KjEshzMwJsdZjWnr/nEbNjekf9L5wzh9nQ4JnBSZzU5BVO5K/m2Zo1yVSeiZ+6PdLEu2laJS"
        "y5Id/VSVOTOaVE2hNIGc5uEM1ht3K5BE4FlkImHPRqAikBt35LOmW/msqZ/P4ugo79b2X0/IvLg/9dmKTxsdTMdOdTcsL6Yd0Gxh"
        "myCain/hboSXao0sCBrMKCFyp6hLXmG8ELIWdQdxyYTJ6ORUkdbuWw5m4LBjt6jaI3VmbuzGEdq20kj/iRwpCPTSejqRLV/JmPJK"
        "jKDXMjebtHUF2io7cup2J6T8dJRc9mTi/RWOLeL2qY4tKyIYupSpqIhVoOw8VsMnslM42VWrRdbV7qIo3NSc8yWsiC7S69Q3qdJO"
        "YcxSXjuZuzY7d+tDttEcS337Umphc/XAuxolq72G5prV86oocHlLXU83Y4cS9ObgfwGaq2Iq"
    ),
    "schema": (
        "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"
        "c3PBfWi389o83o+f/Qdl4NWp"
    ),
    "handler": (
        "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"
        "zdtg/P7s6B/7sIsvxN3tdWQM/+7R2dn/AdYGW/A="
    ),
    "prompt": (
        "eNpFUD1PAzEM3fkVb+xJ1yu6ESSWUrEVxMSG3ItbLOXiKE4qlV+Pj0NiiSPb78NvizcqBLZKQazKRAY9yyQU2RAYkfDOuZ2ij/Cs"
        "syT/JMLmA3tOphjvx7GHpOD9oMVRWQty0askp9nNzRGSRXeLQJGqPaLMUtl6mNisXqmwCzuo8kUCeecqy2sUWxiGoUMzWogrxc8L"
        "679ffYAxlekL2yd3cda1Lm6q+9hERUsMgjVMlOn3plUeN/jUZD5plG/qoH7tjR30txjxwnrUwN2AvVTnEJ5zWdg8ltfjwRmCwPcy"
        "F9Ggj0iKwhPFqS35RTVcKa6prBkGteHuB9Thg1A="
    ),
    "readme": (
        "eNpVkkFv2zAMhe/9FTwmQWYM6WktNgTI2l6GbmuAbreZlliHgCwZkhWsl/32PTpBl10cRiYf3/vkT7RabbfPd0/b7WpF76gdU544"
        "/OolSZnYa5nUpfaG2DkpiThg4NvcQw//9ZAXCkxfH+8gtHiSsXZBHdPnNGhEEXl5Q3+urz+QRo//PmUpdCFQaPGTdhKxZfN+s1mT"
        "s7rQAa9Ttob1RTsXOipcCE57iZIT3roUsY3XxEOnEidpmmZJr/BVyPGIJ3L1mV/m+YQfNQVYn9M8JmRYBB10MtmiZbClnAXdY06T"
        "9OoZJ0e1Z+FQPbb66thpisuGWnYTqo9FOLtDS10tQACmNMnAlGjkwF3mW2o1vqSWhopImY0c3Bz4bNbrgPBQkjK3GjBAaOEUgrnH"
        "AMgcOcwQF8iN8TBlHNqyt3HItYGRZmqX63mmRqF5nfGY7+wU18pSYTNnNdyJFkh81OiM51BxhToqIBt+azG0uCOweVMzGzUywA1d"
        "CqlXJsD2lb3l6itnFDXSbv+MmdynW3P3Kpe5bP5s7d+dWKYf9/tT0K5LvyF3yku771/Afa+RXOCjNLTDVwEHMoz5nBSfJPohNwpy"
        "+dRcXf0FFn8I9g=="
    ),
    "source": (
        "eNqFVE1v20gM/SuELk4Ar7XNMUUPRT8WvaTFdoE9FIuA1jD2oKOhdmbk1A3y3/s4UmylKNCLTY74/R750HjXXFMzaCocbneikgs7"
        "n4vv9FajNGtqIvdiRp+qEf31zIicUGD6ePOOLv6WYdwG3zG91d5HCJEvLULHRXaajnMUGthne3eSO3t7IzErXf15dUVH6kzJtEd8"
        "TciQ1+SjQzCnSTLy9bpLfDd9ydp5DgJJOo3IWl9R006iJEU47rdeYjEjGix30oOP8Gr7ESX6wWtrvSRfdG3peeAM9zkJZMVfTUIX"
        "wfe+WLbsc2+ZOAksEBMNesd4OXj7zRxGh6Lc2HHnNV5u6LOP1AU+yMZa566TnNH8l4YHX4eh9zEou+Y/KAdJ/s6LgVPSKHjBXDGY"
        "CsRbLros6wTBNXW+cKLVR/sWmW5qcoAGk3cn0JguYHy5pl8iunpJSQ4+Iw6iItCezR3z5zoc0jMeQDIx1dJQC6YXtXCuDX6V470m"
        "N7WYTsxwJ2ZMPS+1mW86Fx8XxZ/rq5aVIyehMse0QbehOlXlCWhTTljXrDPcNL9yaOqAK7YmPt+DOXKS7zXUwR9AKFflBTFNnVhR"
        "4f2JF9PXyIMJi2ZyRXtMweb0MO+hYbwvZcjXbTu9PC9og0FtdrrdOG1rMhDoNy5/wGbpBrU9vJh7jerktwGgLgI0j3Dd6/1t0brA"
        "Go0se0mJ+7pu9MuTck3cFeDzapWFU7df0cVyt5+2z/a0yLei4OjKxzuF3UTEIznfA3PEmIg/xjMbJ2tTcDngYueF045JwtloTUHh"
        "JcSUx4nQtj8T+IiPr5NT9v1Wg/8Op5c0ZluFUCRh8dAqbMsr20yY0Z6PoFK3x1IO2Ft1mq2UwEexMmqO80FBurpyN5h67fTf95/X"
        "hOtF261+a7v/w+2UCTfjn+l6UYblKLaFGvMYbMeZeo4Y6OtPH6yB5RilggFS0Qo4o4L2NJU1neX2wbvHNuFwYk0v0ToKMd/VTIlV"
        "CyFLwi1q9R5b/fgDnQYiqA=="
    ),
}

def _u(key):
    return zlib.decompress(base64.b64decode(DATA[key])).decode("utf-8")


def _plugin_dir():
    try:
        from qgis.core import QgsApplication

        cand = os.path.join(QgsApplication.qgisSettingsDirPath(), "python", "plugins", "qgis_claude_agent")
        if os.path.isdir(cand):
            return cand
    except Exception:
        pass
    cand = os.path.join(os.environ.get("APPDATA", ""), "QGIS", "QGIS3", "profiles", "default", "python", "plugins", "qgis_claude_agent")
    if os.path.isdir(cand):
        return cand
    raise RuntimeError("No encuentro la carpeta del plugin qgis_claude_agent.")


def _read(base, name):
    with open(os.path.join(base, name), "r", encoding="utf-8", newline="") as fh:
        return fh.read()


class _Doc:
    """Texto con anclajes que respeta CRLF si el archivo lo usa."""

    def __init__(self, text):
        self.crlf = "\r\n" in text
        self.text = text.replace("\r\n", "\n")

    def has(self, needle):
        return needle in self.text

    def insert_before_any(self, anchors, new, label):
        for anchor in anchors:
            if self.text.count(anchor) == 1:
                self.text = self.text.replace(anchor, new + anchor, 1)
                return
        raise LookupError(f"anclaje no unico o ausente: {label}")

    def replace_once(self, old, new, label):
        if self.text.count(old) != 1:
            raise LookupError(f"anclaje no unico o ausente: {label}")
        self.text = self.text.replace(old, new, 1)

    def out(self):
        return self.text.replace("\n", "\r\n") if self.crlf else self.text


def aplicar(base=None, escribir=True):
    base = base or _plugin_dir()
    report, changed, backups = [], {}, []
    meta_text = _read(base, "metadata.txt")
    m = re.search(r"^version=(\d+)\.(\d+)\.(\d+)", meta_text, re.M)
    if not m:
        raise RuntimeError("metadata.txt sin version=")
    old_ver = ".".join(m.groups())
    new_ver = f"{m.group(1)}.{m.group(2)}.{int(m.group(3)) + 1}"
    try:
        # ---- portalone.py (archivo nuevo)
        mod_path = os.path.join(base, "portalone.py")
        new_mod = _u("mod")
        old_mod = _read(base, "portalone.py") if os.path.exists(mod_path) else None
        if old_mod is not None and old_mod.replace("\r\n", "\n") == new_mod:
            report.append("portalone.py: ya aplicado")
        else:
            changed["portalone.py"] = new_mod
        # ---- webtools.py
        w = _Doc(_read(base, "webtools.py"))
        if w.has("_tool_portal_geoestadistico"):
            report.append("webtools.py: ya aplicado")
        else:
            imp = re.search(r"^from \. import ([^\n]*)$", w.text, re.M)
            if not imp or "geodata" not in imp.group(1):
                raise LookupError("webtools.py / linea 'from . import ...'")
            if "portalone" not in imp.group(1):
                w.text = w.text[: imp.start()] + "from . import " + imp.group(1) + ", portalone" + w.text[imp.end():]
            if not re.search(r"^import datetime$", w.text, re.M):
                w.replace_once("import csv\n", "import csv\nimport datetime\n", "webtools.py / import datetime")
            for name in ("NET_TOOLS", "DATA_WRITE_TOOLS"):
                mm = re.search(r"^%s = \{[^\n]*\}$" % name, w.text, re.M)
                if not mm or '"weather_data"' not in mm.group(0):
                    raise LookupError(f"webtools.py / {name}")
                w.text = w.text[: mm.start()] + mm.group(0).replace('"weather_data"', '"weather_data", "portal_geoestadistico"', 1) + w.text[mm.end():]
            w.insert_before_any(['    {\n        "name": "weather_models",', '    {\n        "name": "ewds_download",', '    {\n        "name": "capture_map",'], _u("schema"), "webtools.py / esquema")
            w.insert_before_any(["    # ================================================================ weather_models\n", "    # ================================================================== ewds\n", "    # ======================================================= capture_map\n"], _u("handler"), "webtools.py / manejador")
            changed["webtools.py"] = w.out()
        # ---- agent.py (linea de prompt)
        a = _Doc(_read(base, "agent.py"))
        if a.has("portal_geoestadistico"):
            report.append("agent.py: ya aplicado")
        else:
            a.insert_before_any(["- Para comparar modelos meteorologicos", "- Para caudal/inundaciones (GloFAS", "- Para radar SAR", "- Para tiempo y clima"], _u("prompt"), "agent.py / lineas de datos")
            changed["agent.py"] = a.out()
        # ---- catalog.json (fuente nueva: sus anfitriones quedan permitidos sin preguntar)
        cat = json.loads(_read(base, "catalog.json"))
        if any(e.get("id") == "portal_geoestadistico_one" for e in cat["sources"]):
            report.append("catalog.json: ya aplicado")
        else:
            cat["sources"].append(json.loads(_u("source")))
            changed["catalog.json"] = json.dumps(cat, ensure_ascii=False, indent=2)
        # ---- metadata.txt y README.md (solo si hubo cambios)
        if changed:
            mt = _Doc(meta_text)
            mt.replace_once(f"version={old_ver}", f"version={new_ver}", "metadata.txt / version")
            if "changelog=" in mt.text:
                mt.replace_once("changelog=", f"changelog={new_ver} - Republica Dominicana: herramienta portal_geoestadistico (Portal Geoestadistico de la ONE: ~339 indicadores unidos a limites provincia/municipio/distrito y capas oficiales del GeoNode)\\n", "metadata.txt / changelog")
            changed["metadata.txt"] = mt.out()
            if os.path.exists(os.path.join(base, "README.md")):
                rd = _Doc(_read(base, "README.md"))
                mm = re.search(r"^> \*\*\d+\.\d+\.\d+\*\*", rd.text, re.M)
                if mm and "portal_geoestadistico" not in rd.text:
                    rd.text = rd.text[: mm.start()] + _u("readme").replace("> **@@VER@@**", f"> **{new_ver}**", 1) + rd.text[mm.start():]
                    changed["README.md"] = rd.out()
    except LookupError as exc:
        return "NO SE HA CAMBIADO NADA: " + str(exc) + ". Tu version difiere de lo esperado; avisame para adaptar el parche."
    if not changed:
        return "Nada que hacer: " + "; ".join(report)
    if not escribir:
        return "Simulacion correcta. Se modificarian: " + ", ".join(sorted(changed)) + f" (version {old_ver} -> {new_ver})."
    bk = os.path.join(base, f"_backup_v{old_ver}_pre_portal")
    os.makedirs(bk, exist_ok=True)
    for name in changed:
        if os.path.exists(os.path.join(base, name)):
            shutil.copy2(os.path.join(base, name), os.path.join(bk, name))
    for name, text in changed.items():
        with open(os.path.join(base, name), "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    return f"Parche aplicado ({old_ver} -> {new_ver}). Archivos: " + ", ".join(sorted(changed)) + f". Copia de seguridad en {bk}. Recarga el plugin o reinicia QGIS."


if __name__ == "__main__":
    try:
        print(aplicar())
    except Exception as exc:
        print("ERROR:", exc)
