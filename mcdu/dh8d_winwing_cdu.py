"""Infoseite fuer die DH8D-fs (tcplanes) auf dem WinCtrl MCDU.

Zeigt Werte, die das Flugzeug selbst ausgibt (FMS-Fuehrung, AFCS, Flugdaten). Das ist NICHT
der Bildschirm des FMS: dessen Text gibt das Flugzeug nicht nach aussen.
Das Skript liest nur. Die Seite waehlt das MobiFlight-Profil ueber L:MF_DH8D_INFO_PAGE.

Start mit dem Python von MobiFlight, siehe README. Zum Ansehen ohne MCDU:  --print
"""
import asyncio
import ctypes as C
import importlib.util
import json
import logging
import os
import struct
import sys
from pathlib import Path

URL = "ws://localhost:8320/winwing/cdu-captain"
COLS, ROWS = 24, 14

AVARS = {
    "ias": ("AIRSPEED INDICATED", "knots"), "gs": ("GROUND VELOCITY", "knots"), "tas": ("AIRSPEED TRUE", "knots"),
    "wdir": ("AMBIENT WIND DIRECTION", "degrees"), "wspd": ("AMBIENT WIND VELOCITY", "knots"),
    "magvar": ("MAGVAR", "degrees"), "sat": ("AMBIENT TEMPERATURE", "celsius"),
    "fuel": ("FUEL TOTAL QUANTITY WEIGHT", "pounds"), "gw": ("TOTAL WEIGHT", "pounds"),
    "utc": ("E:ZULU TIME", "seconds"),
    "hdg": ("AUTOPILOT HEADING LOCK DIR", "degrees"), "alt": ("AUTOPILOT ALTITUDE LOCK VAR", "feet"),
}
LVARS = {
    "ready": "DH8D_SYS_READY", "v_l": "DH8D_V_L_ESS", "v_r": "DH8D_V_R_ESS", "page": "MF_DH8D_INFO_PAGE",
    "lnav": "DH8D_FMS_LNAV", "mode": "DH8D_FMS_MODE", "dist": "DH8D_FMS_DIST", "dtk": "DH8D_FMS_DTK", "xtk": "DH8D_FMS_XTK",
    "vnav": "DH8D_FMS_VNAV", "vdev": "DH8D_FMS_VDEV", "vsreq": "DH8D_FMS_VSREQ", "tod": "DH8D_FMS_TOD",
    "wn": "DH8D_FMS_MAP_N", "wto": "DH8D_FMS_MAP_TO", "wdto": "DH8D_FMS_MAP_DTO",
    "ap": "DH8D_AP_ENGAGED", "yd": "DH8D_YD_ENGAGED", "cpl": "DH8D_AFCS_CPL",
    "lat": "DH8D_FMA_LAT", "lat_arm": "DH8D_FMA_LAT_ARM", "vert": "DH8D_FMA_VERT", "vert_arm": "DH8D_FMA_VERT_ARM",
    "hpa1": "DH8D_BARO_HPA1", "hpa2": "DH8D_BARO_HPA2", "std1": "DH8D_BARO_STD1", "std2": "DH8D_BARO_STD2",
    "in1": "DH8D_BARO_IN1", "in2": "DH8D_BARO_IN2",
}
VARS = {**AVARS, **{k: ("L:" + v, "number") for k, v in LVARS.items()}}

# Codes aus afcs.h (LatMode, VertMode, VertArm) und nav.h (FmsView.mode)
LAT = {0: "---", 1: "WINGS LVL", 2: "ROLL HOLD", 3: "HDG HOLD", 4: "HDG SEL", 5: "VOR", 6: "VOR OS", 7: "VOR APP", 8: "LOC",
       9: "BC", 10: "LNAV", 11: "GA", 12: "VOR APP OS"}
VERT = {0: "---", 1: "PITCH HOLD", 2: "GA", 3: "IAS", 4: "VS", 5: "ALT", 6: "ALT*", 7: "GS", 8: "VNAV"}
VERT_ARM = ((1, "ALT SEL"), (2, "GS"), (4, "VNAV"))
FMS_MODE = {0: "---", 1: "FPL / DTO", 2: "HDG", 3: "HDG INTCPT", 4: "HOLDING", 5: "PVOR"}
LB_KG = 0.45359237


# ---- Seiten: je Zeile (Beschriftung, Wert, Farbe) ------------------------------------------
def page_nav(v):
    ok, n = v["lnav"] > 0, round(v["wn"])
    to = round(v["wto"]) + 1 - round(v["wdto"])
    ete = v["dist"] / v["gs"] * 60 if ok and v["gs"] > 30 else None
    vn = v["vnav"] > 0
    return "FMS NAV", [
        ("FMS MODE", FMS_MODE.get(round(v["mode"]), "---"), "g"),
        ("TO WPT", f"{to} OF {n}" if n > 0 and v["wto"] >= 0 else "---", "m"),
        ("DIST", f"{v['dist']:.1f} NM" if ok else "---", "g"),
        ("ETE", f"{int(ete // 60)}:{int(ete % 60):02d}" if ete is not None and ete < 6000 else "---", "g"),
        ("DTK", f"{round(v['dtk']) % 360 or 360:03d}°" if ok else "---", "g"),
        ("XTK", f"{'R' if v['xtk'] > 0 else 'L'} {abs(v['xtk']):.2f} NM" if ok else "---", "g"),
        ("VNAV DEV", f"{v['vdev']:+.0f} FT" if vn else "---", "g"),
        ("VS REQ", f"{v['vsreq']:+.0f} FPM" if vn else "---", "g"),
        ("TO TOD", f"{v['tod']:.1f} NM" if v["tod"] > 0 else "---", "g"),
    ]


def page_afcs(v):
    s = "2" if v["cpl"] > 0 else "1"
    baro = "STD" if v["std" + s] > 0 else f"{v['hpa' + s] / 33.8638866667:.2f} IN" if v["in" + s] > 0 else f"{v['hpa' + s]:.0f} HPA"
    arm = " ".join(t for bit, t in VERT_ARM if round(v["vert_arm"]) & bit)
    return "AFCS", [
        ("AP", "ON" if v["ap"] > 0 else "OFF", "g" if v["ap"] > 0 else "a"),
        ("YD", "ON" if v["yd"] > 0 else "OFF", "g" if v["yd"] > 0 else "a"),
        ("HSI SEL", "RIGHT" if v["cpl"] > 0 else "LEFT", "g"),
        ("LAT", LAT.get(round(v["lat"]), "?"), "g"),
        ("LAT ARM", LAT.get(round(v["lat_arm"]), "?"), "w"),
        ("VERT", VERT.get(round(v["vert"]), "?"), "g"),
        ("V ARM", arm or "---", "w"),
        ("HDG SEL", f"{round(v['hdg']) % 360 or 360:03d}°", "c"),
        ("ALT SEL", f"{round(v['alt'] / 100) * 100} FT", "c"),
        ("BARO", baro, "c"),
    ]


def page_flight(v):
    t = int(v["utc"]) % 86400
    wind = f"{round(v['wdir'] - v['magvar']) % 360 or 360:03d}°/{v['wspd']:.0f} KT"
    return "FLIGHT", [
        ("UTC", f"{t // 3600:02d}:{t // 60 % 60:02d}", "w"),
        ("IAS", f"{v['ias']:.0f} KT", "g"),
        ("TAS", f"{v['tas']:.0f} KT", "g"),
        ("GS", f"{v['gs']:.0f} KT", "g"),
        ("WIND MAG", wind, "g"),
        ("SAT", f"{v['sat']:+.0f}°C", "g"),
        ("FUEL", f"{v['fuel'] * LB_KG:.0f} KG", "g"),
        ("GROSS WT", f"{v['gw'] * LB_KG:.0f} KG", "g"),
    ]


PAGES = (page_nav, page_afcs, page_flight)


def render(v):
    """Werte -> 14 x 24 Zellen fuer MobiFlight: [] oder [Zeichen, Farbe, 1 = klein]."""
    cells = [[] for _ in range(COLS * ROWS)]

    def put(row, col, text, color, small=0):
        for i, ch in enumerate(text[:COLS - col]):
            if ch != " ":
                cells[row * COLS + col + i] = [ch, color, small]

    if v is None or max(v["v_l"], v["v_r"]) <= 18:      # kein Flugzeug oder ohne Strom: dunkel
        return cells
    if v["ready"] < 1:
        put(6, 5, "DH8D STARTING", "a")
        return cells
    k = round(v["page"]) % len(PAGES)
    title, rows = PAGES[k](v)
    put(0, 1, title, "c")
    put(0, COLS - 4, f"{k + 1}/{len(PAGES)}", "w", 1)
    for i, (label, value, color) in enumerate(rows):
        value = value[:COLS - len(label) - 1]
        put(2 + i, 0, label, "w", 1)
        put(2 + i, COLS - len(value), value, color)
    put(13, 0, "INFO ONLY - NO FMS PAGE", "e", 1)
    return cells


def as_text(cells):
    return "\n".join("".join(c[0] if c else " " for c in cells[r * COLS:(r + 1) * COLS]) for r in range(ROWS))


# ---- SimConnect, nur lesen -------------------------------------------------------------------
class Sim:
    PERIOD_SIM_FRAME, FLAG_CHANGED, INTERVAL = 3, 1, 5

    def __init__(self):
        spec = importlib.util.find_spec("SimConnect")
        if not spec:
            sys.exit("SimConnect fehlt: bitte mit dem Python von MobiFlight starten (siehe README).")
        self.d = C.WinDLL(str(Path(spec.origin).with_name("SimConnect.dll")))
        self.h = None

    def open(self):
        h = C.c_void_p()
        if self.d.SimConnect_Open(C.byref(h), b"DH8D MCDU Info", None, 0, None, 0) != 0:
            return False
        self.h = h
        for name, unit in VARS.values():
            # Zeit ist eine E:-Variable; SimConnect kennt sie ohne Vorsatz
            self.d.SimConnect_AddToDataDefinition(h, 1, name.removeprefix("E:").encode(), unit.encode(), 4, C.c_float(0), 0xFFFFFFFF)
        self.d.SimConnect_RequestDataOnSimObject(h, 1, 1, 0, self.PERIOD_SIM_FRAME, self.FLAG_CHANGED, 0, self.INTERVAL, 0)
        return True

    def close(self):
        if self.h:
            self.d.SimConnect_Close(self.h)
            self.h = None

    def poll(self):
        """Neueste Werte, None = nichts Neues, False = Sim beendet."""
        out, p, n = None, C.c_void_p(), C.c_uint()
        while self.d.SimConnect_GetNextDispatch(self.h, C.byref(p), C.byref(n)) == 0:
            b = C.string_at(p, n.value)
            kind = struct.unpack_from("<I", b, 8)[0]
            if kind == 3:
                return False
            if kind == 1:
                logging.warning("SimConnect-Ausnahme %s", struct.unpack_from("<III", b, 12))
            if kind == 8:
                out = dict(zip(VARS, struct.unpack_from(f"<{len(VARS)}d", b, 40)))
        return out


# ---- Ablauf ------------------------------------------------------------------------------------
async def feed(sim, state):
    while True:
        if not sim.h:
            if not sim.open():
                await asyncio.sleep(5)
                continue
            logging.info("SimConnect verbunden")
        v = sim.poll()
        if v is False:
            logging.info("Simulator beendet")
            sim.close()
            state["v"] = None
        elif v:
            state["v"] = v
        await asyncio.sleep(0.1)


async def show(state):
    import websockets
    while True:
        try:
            async with websockets.connect(URL, ping_interval=None) as ws:
                logging.info("MCDU verbunden")
                await ws.send(json.dumps({"Target": "Font", "Data": "Collins"}))
                await asyncio.sleep(1)
                last = None
                try:
                    while True:
                        data = json.dumps({"Target": "Display", "Data": render(state["v"])})
                        if data != last:
                            await ws.send(data)
                            last = data
                        await asyncio.sleep(0.2)
                finally:
                    await ws.send(json.dumps({"Target": "Display", "Data": render(None)}))
        except (OSError, websockets.WebSocketException) as e:
            logging.warning("MobiFlight nicht erreichbar (%s), neuer Versuch in 5 s", e)
            await asyncio.sleep(5)


async def main():
    sim, state = Sim(), {"v": None}
    try:
        await asyncio.gather(feed(sim, state), show(state))
    finally:
        sim.close()


def print_once():
    sim = Sim()
    if not sim.open():
        sys.exit("Simulator nicht erreichbar")
    import time
    end, v = time.time() + 10, None
    while time.time() < end and not v:
        v = sim.poll()
        time.sleep(0.05)
    sim.close()
    if not v:
        sys.exit("Keine Daten: ist die DH8D geladen?")
    for k in range(len(PAGES)):
        print(as_text(render({**v, "page": k})), end="\n" + "-" * COLS + "\n")


if __name__ == "__main__":
    logging.basicConfig(level=os.environ.get("LOGLEVEL", "INFO").upper(), format="%(levelname)s: %(message)s")
    sys.stdout.reconfigure(encoding="utf-8")
    if "--print" in sys.argv:
        print_once()
    else:
        try:
            asyncio.run(main())
        except KeyboardInterrupt:
            pass
